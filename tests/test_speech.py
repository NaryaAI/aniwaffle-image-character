"""Offline tests of the spoken side: cutting replies into sentences, and the streaming connection against a small stand-in server."""
import asyncio
import base64
import json

import pytest
from aiohttp import web
from livekit.agents import APIStatusError
from livekit.agents.types import APIConnectOptions
from livekit.agents.utils import http_context

from app.speech import MARK, Script, Waffle


def cut(text, size):
    s = Script()
    return [x.strip() for i in range(0, len(text), size) for x in s.push(text[i:i + size])] + [x.strip() for x in s.end()]


@pytest.mark.parametrize("text, spoken", [
    ("<happy>わあ、来てくれたんだ！</happy>今日はどうだった？", ["<happy>わあ、来てくれたんだ！</happy>", "今日はどうだった？"]),
    ("<sad>それはつらかったね。でも大丈夫だよ。</sad>話してみて。", ["<sad>それはつらかったね。</sad>", "<sad>でも大丈夫だよ。</sad>", "話してみて。"]),
    ("Hi! It is Dr. Smith, 3.5 miles away. [laughing] Come over.", ["Hi! It is Dr. Smith, 3.5 miles away.", "[laughing] Come over."]),
    ("<b>Bold</b> *words* and <shouting>noise</shouting> 😀 here", ["Bold words and noise  here"]),
    ("When x<y this still makes sense", ["When x\\<y this still makes sense"]),
    ("[surprised]え、本当？[/surprised]すごいね！[happy]うれしい。よかった！[/happy]", ["<surprised>え、本当？</surprised>すごいね！", "<happy>うれしい。よかった！</happy>"]),
    ("[sad]Oh, that hurts.[/sad] Tell me [sighing] more [reads note] please", ["<sad>Oh, that hurts.</sad>", "Tell me [sighing] more  please"]),
    ("<happy>Never closed. Still going", ["<happy>Never closed.</happy>", "<happy> Still going</happy>"]),
    ("Cut off in a tag <hap", ["Cut off in a tag"]),
])
def test_replies_become_sentences_whatever_the_pieces(text, spoken):
    assert {tuple(cut(text, n)) for n in (1, 2, 3, 7, 999)} == {tuple(spoken)}
    for s in spoken:
        tags = [m for m in MARK.finditer(s) if m[2]]
        assert len(tags) % 2 == 0 and all(a[2] == b[2] and not a[1] and b[1] for a, b in zip(tags[::2], tags[1::2]))


async def talk(answer, status=101):
    """Says two sentences to a stand-in for wss://aniwaffle.com/v1/tts/stream. Returns the seconds of sound and what arrived there."""
    got = []

    async def stream(req):
        if status != 101:
            return web.Response(status=status)
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        async for m in ws:
            got.append(json.loads(m.data))
            for e in answer(got[-1]):
                await ws.send_json(e)
        return ws
    app = web.Application()
    app.router.add_get("/v1/tts/stream", stream)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    origin = "http://127.0.0.1:%d" % site._server.sockets[0].getsockname()[1]
    try:
        async with http_context.open():
            s = Waffle(api_key="k", voice="v", model="m", origin=origin).stream(conn_options=APIConnectOptions(max_retry=0, timeout=5))
            s.push_text("Hello there, friend. How are")
            s.push_text(" you today?")
            s.end_input()
            seconds = sum([a.frame.duration async for a in s])
            await s.aclose()
            return seconds, got
    finally:
        await runner.cleanup()


def test_a_reply_is_spoken_sentence_by_sentence():
    def answer(e):
        if e["event"] == "flush":
            yield {"event": "audio", "audio": base64.b64encode(b"\1\0" * 12000).decode()}
        if e["event"] == "stop":
            yield {"event": "finish"}
    seconds, got = asyncio.run(talk(answer))
    assert abs(seconds - 1) < .05
    assert got[0]["request"] == {"voice_id": "v", "model": "m", "output_format": "pcm_24000", "realtime": True}
    assert [e.get("text", "").strip() or e["event"] for e in got[1:]] == ["Hello there, friend.", "flush", "How are you today?", "flush", "stop"]


def test_a_refused_key_and_an_empty_account_are_told_apart_from_a_bad_network():
    with pytest.raises(APIStatusError) as e:
        asyncio.run(talk(lambda e: [], status=401))
    assert e.value.status_code == 401 and not e.value.retryable
    with pytest.raises(APIStatusError) as e:
        asyncio.run(talk(lambda e: [{"event": "error", "code": "insufficient_credit", "detail": "empty", "retryable": False}] if e["event"] == "start" else []))
    assert e.value.status_code == 402 and not e.value.retryable
