"""One client for the Gemini Interactions API: picture edits and structured answers about pictures."""
import base64
import io
import json
import logging
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import httpx
from PIL import Image

from . import config

log = logging.getLogger("gemini")
EDIT_MODEL = "gemini-nano-banana-3"
LOOK_MODEL = ("gemini-3.8-flash", "low")         # exact, but one answer in ten takes over ten seconds
QUICK_MODEL = ("gemini-3.5-flash", "minimal")    # two to four seconds, boxes a little less tight
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
_http = httpx.Client(limits=httpx.Limits(max_connections=60))
_race = ThreadPoolExecutor(32, "ask")
SLOW = {QUICK_MODEL: 5, LOOK_MODEL: 9}           # seconds until a second attempt starts


class ModelError(RuntimeError):
    """The model refused, answered nothing usable, or could not be reached after retries."""


def _part(p, kind="PNG"):
    if isinstance(p, str):
        return {"type": "text", "text": p}
    role, im = p if isinstance(p, tuple) else (None, p)
    b = io.BytesIO()
    im.save(b, kind, **({"quality": 92} if kind == "JPEG" else {"compress_level": 3}))
    d = {"type": "image", "mime_type": "image/" + kind.lower(), "data": base64.b64encode(b.getvalue()).decode()}
    if role:
        d["annotations"] = [{"type": "image_metadata", "reference_type": role}]
    return d


def _post(body, timeout, tries=3):
    err = ""
    for k in range(tries):
        try:
            r = _http.post(URL, headers={"x-goog-api-key": config.key("gemini"), "Api-Revision": "2026-05-20"}, json=body, timeout=timeout)
        except httpx.HTTPError as e:
            err = type(e).__name__
            continue
        if r.status_code < 400:
            return r.json()
        err = f"{r.status_code} {r.text[:200]}"
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        time.sleep(1.5 * (k + 1))
    log.warning("%s failed: %s", body["model"], err)
    raise ModelError(err)


def _content(d, kind):
    return [c for s in d.get("steps") or d.get("outputs") or [] if s.get("type") == "model_output" for c in s.get("content") or [] if c.get("type") == kind]


def _answer(body, timeout):
    try:
        return json.loads("".join(c.get("text", "") for c in _content(_post(body, timeout), "text")))
    except ValueError as e:
        raise ModelError("the answer was not valid JSON") from e


def first(job, slow):
    """The first good answer. A second, identical attempt starts when the first is slow or has failed."""
    going, error = {_race.submit(job)}, None
    for again in (True, False):
        end = time.monotonic() + slow if again else None
        while going:
            done, going = wait(going, max(0, end - time.monotonic()) if again else None, FIRST_COMPLETED)
            for f in done:
                error = f.exception()
                if not error:
                    return f.result()
            if not done:
                break
        if again:
            going.add(_race.submit(job))
    raise error


def ask(parts, schema, model=LOOK_MODEL, timeout=45):
    body = {"model": model[0], "input": [_part(p, "JPEG") for p in parts], "generation_config": {"thinking_level": model[1]},
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema}}
    return first(lambda: _answer(body, timeout), SLOW[model])


def edit(parts, timeout=75):
    d = _post({"model": EDIT_MODEL, "input": [_part(p) for p in parts], "generation_config": {"thinking_level": "minimal"},
               "response_modalities": ["text", "image"],
               "response_format": {"type": "image", "mime_type": "image/png", "image_size": "1K", "aspect_ratio": "1:1"}}, timeout, tries=2)
    out = [c for c in _content(d, "image") if c.get("data")]
    if not out:
        raise ModelError(f"no picture, status {d.get('status')}")
    return Image.open(io.BytesIO(base64.b64decode(out[0]["data"]))).convert("RGB")
