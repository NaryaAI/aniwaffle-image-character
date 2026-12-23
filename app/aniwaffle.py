"""Aniwaffle's public API: speech for greetings, the list of voices and Voice Design. Calls speak through app/speech.py."""
import hashlib
import io
import time
import uuid
import wave

import httpx

from . import config

_http = httpx.Client(timeout=45)
MOOD_TAG = {"happy": "happy", "shy": "embarrassed", "surprised": "surprised", "sad": "sad"}
_voices = {}                     # hash of the key -> (time, answer)


class ApiError(RuntimeError):
    def __init__(self, status, code, detail):
        super().__init__(f"{status} {code} {detail}")
        self.status, self.code = status, code


def call(method, path, body=None, headers=None, tries=1, ok=()):
    for k in range(tries):
        try:
            r = _http.request(method, config.get("ANIWAFFLE_ORIGIN") + "/v1" + path, json=body, headers={"Authorization": f"Bearer {config.key('aniwaffle')}", **(headers or {})})
        except httpx.HTTPError as e:
            if k + 1 == tries:
                raise ApiError(0, "unreachable", type(e).__name__) from e
            time.sleep(.6 * (k + 1))
            continue
        if r.status_code < 400 or r.status_code in ok:
            return r
        if r.status_code in (429, 500, 502, 503, 504) and k + 1 < tries:
            time.sleep(min(4, float(r.headers.get("retry-after") or 0) or .6 * (k + 1)))
            continue
        try:
            d = r.json()
        except ValueError:
            d = {}
        raise ApiError(r.status_code, d.get("code", ""), str(d.get("detail", r.text))[:200])


def say(text, voice, mood="neutral"):
    """Speech as a WAV file."""
    if mood in MOOD_TAG:
        text = f"<{MOOD_TAG[mood]}>{text}</{MOOD_TAG[mood]}>"
    body = {"text": text, "voice_id": voice, "model": config.get("ANIWAFFLE_TTS_MODEL"), "output_format": "pcm_24000", "realtime": True}
    r = call("POST", "/tts", body, {"Idempotency-Key": str(uuid.uuid4())}, tries=3)
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(r.content[: len(r.content) // 2 * 2])
    return b.getvalue()


def voices():
    """Every voice this key can use, including the workspace's own ones: id -> name."""
    key, now = hashlib.sha256(config.key("aniwaffle").encode()).hexdigest(), time.time()
    at, found = _voices.get(key, (0, None))
    if now - at > 300:
        found = {v["id"]: v["name"] for v in call("GET", "/voices", tries=2).json()["voices"] if "tts" in v.get("capabilities", ["tts"])}
        for old in [k for k, (at, _) in list(_voices.items()) if now - at > 300]:
            _voices.pop(old, None)
        _voices[key] = (now, found)
    return found


def sample(voice, lang):
    """A short WAV of the voice."""
    return call("POST", f"/voices/{voice}/preview", {"language": "en" if lang == "en" else "ja"}, tries=2).content


def design(description, lang):
    """Three candidate drafts. Subscription workspaces get three per request, pay-as-you-go ones a single one."""
    def once(_=0):
        d = call("POST", "/voice-designs", {"description": description, "language": "en" if lang == "en" else "ja"}).json()
        return d.get("candidate_ids") or [d["draft_id"]]
    ids = once()
    if len(ids) < 3:
        with config.Pool(2) as ex:
            ids += [i for more in ex.map(once, range(3 - len(ids))) for i in more]
    return ids


def design_preview(draft, text):
    return call("POST", f"/voice-designs/{draft}/preview", {"text": text[:80]}).content


def design_save(draft, name, wait=60):
    """Save a candidate as a workspace voice and wait until it can speak."""
    d = call("POST", f"/voice-designs/{draft}/save", {"name": name[:120]}, tries=3).json()
    end = time.time() + wait
    while d["state"] not in ("ready", "failed", "deleted") and time.time() < end:
        time.sleep(1.2)
        d = {**d, **call("GET", f"/voice-designs/{draft}", tries=3).json()}
    if d["state"] != "ready":
        raise ApiError(0, "voice_not_ready", d["state"])
    _voices.clear()
    return d["voice_id"]


def delete_voice(id):
    call("DELETE", f"/voices/{id}", tries=2, ok=(404,))
    _voices.clear()
