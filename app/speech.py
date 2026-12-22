"""Aniwaffle as a LiveKit text-to-speech service, over the public streaming endpoint: https://aniwaffle.com/docs/streaming

One WebSocket per reply. The reply is cut into sentences while the language model is still writing, so the first sentence is
heard early. Aniwaffle reads feelings from tags, <happy>like this</happy>, which must be closed before each cut. The language model may
also write them [happy]like this[/happy]: LiveKit removes some of the first kind from captions and from the history."""
import asyncio
import base64
import json
import re

from livekit.agents import APIConnectionError, APIStatusError, tts, utils
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS

RATE = 24000
SPANS = "happy|sad|angry|afraid|surprised|embarrassed|whispering"
SOUNDS = "laughing|sighing|gasping|sniffing|crying"
MARK = re.compile(rf"[<\[](/?)({SPANS})[>\]]|\[(?:{SOUNDS})\]")
JUNK = re.compile(r"</?[A-Za-z][\w-]*\s*/?>|\[[^\[\]]{0,40}\]|[*#_`~]+|[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f\u200d]+")
CLOSER = rf"(?:[」』）)\]\"'”’]|[<\[]/(?:{SPANS})[>\]])*"
# A sentence is over once something follows it. An English full stop needs a space after it, and "Dr." is no end.
END = re.compile(rf"(?:[。！？!?…]+{CLOSER}(?=[^。！？!?…」』）)\]\"'”’<\[])|[。！？!?…]+{CLOSER}(?=[<\[]\w)|(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\bSt)\.{CLOSER}(?=\s+\S)|\n+(?=\S))")
SHORTEST = 6                  # letters; a shorter sentence is spoken together with the next one


def letters(text):
    return sum(c.isalnum() for c in MARK.sub("", text))


class Script:
    """Turns pieces of a reply into sentences that can be spoken: only known tags, each closed where it belongs."""

    def __init__(self):
        self.rest, self.mood = "", None

    def push(self, piece):
        self.rest += piece
        start = 0
        while m := END.search(self.rest, start):
            start = m.end()
            if letters(self.rest[:start]) >= SHORTEST:
                yield from self._cut(start)
                start = 0

    def end(self):
        self.rest = re.sub(r"[<\[]/?\w*$", "", self.rest)          # a tag the reply was cut off in
        yield from self._cut(len(self.rest))

    def _cut(self, at):
        text, self.rest = self.rest[:at], self.rest[at:]
        out, pos = f"<{self.mood}>" if self.mood else "", 0
        for m in [*MARK.finditer(text), None]:
            plain = JUNK.sub("", text[pos:m.start() if m else None])
            out += re.sub(r"([\\<\[])", r"\\\1", plain)
            if not m:
                break
            pos = m.end()
            if not m[2]:
                out += m[0]                       # a sound such as [laughing]
            elif not m[1]:
                out += (f"</{self.mood}>" if self.mood else "") + f"<{m[2]}>"
                self.mood = m[2]
            elif self.mood:                       # whichever tag they close, only one is open
                out += f"</{self.mood}>"
                self.mood = None
        out = re.sub(rf"<({SPANS})>\s*</\1>", "", out + (f"</{self.mood}>" if self.mood else ""))
        if letters(out):
            yield out


class Waffle(tts.TTS):
    def __init__(self, *, api_key, voice, model, origin):
        super().__init__(capabilities=tts.TTSCapabilities(streaming=True), sample_rate=RATE, num_channels=1)
        self._url = origin.replace("http", "ws", 1) + "/v1/tts/stream"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._start = {"event": "start", "request": {"voice_id": voice, "model": model, "output_format": f"pcm_{RATE}", "realtime": True}}

    model = property(lambda self: self._start["request"]["model"])
    provider = property(lambda self: "Aniwaffle")

    def synthesize(self, text, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        return self._synthesize_with_stream(text, conn_options=conn_options)

    def stream(self, *, conn_options=DEFAULT_API_CONNECT_OPTIONS):
        return Reply(tts=self, conn_options=conn_options)


class Reply(tts.SynthesizeStream):
    async def _run(self, out):
        name = utils.shortuuid()
        out.initialize(request_id=name, sample_rate=RATE, num_channels=1, mime_type="audio/pcm", stream=True)
        out.start_segment(segment_id=name)
        try:
            # Connecting overlaps with the language model. Closing the socket early, when the visitor interrupts, stops the speech.
            async with utils.http_context.http_session().ws_connect(self._tts._url, headers=self._tts._headers, heartbeat=10) as ws:
                writing = asyncio.create_task(self._write(ws))
                try:
                    await self._listen(ws, out, writing)
                finally:
                    await utils.aio.cancel_and_wait(writing)
        except APIStatusError:
            raise
        except Exception as e:
            status = getattr(e, "status", None)          # the handshake was refused
            raise (APIStatusError(str(e), status_code=status, retryable=status >= 429) if status else APIConnectionError()) from e
        out.end_segment()

    async def _write(self, ws):
        script, spoken = Script(), False
        await ws.send_json(self._tts._start)

        async def send(sentences):
            nonlocal spoken
            for s in sentences:
                self._mark_started()
                spoken = True
                await ws.send_json({"event": "text", "text": s})
                await ws.send_json({"event": "flush"})
        async for piece in self._input_ch:
            if isinstance(piece, str):
                await send(script.push(piece))
        await send(script.end())
        await (ws.send_json({"event": "stop"}) if spoken else ws.close())

    async def _listen(self, ws, out, writing):
        async for m in ws:
            e = json.loads(m.data)
            if e["event"] == "audio":
                out.push(base64.b64decode(e["audio"]))
            elif e["event"] == "finish":
                return
            elif e["event"] == "error":
                code = e.get("code", "unknown")
                status = {"unauthorized": 401, "api_key_disabled": 401, "insufficient_credit": 402, "rate_limited": 429}.get(code, 400 if not e.get("retryable") else 503)
                raise APIStatusError(f"Aniwaffle: {code}: {e.get('detail', '')}"[:200], status_code=status, request_id=e.get("request_id"), retryable=bool(e.get("retryable")))
        if not writing.done() or writing.exception() or not ws.closed or ws.close_code not in (1000, None):
            raise APIConnectionError(f"the connection closed early ({ws.close_code})")
