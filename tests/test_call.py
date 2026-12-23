"""A whole typed call through the real LiveKit server and worker. Small stand-ins answer for OpenAI and Aniwaffle, so it needs no keys."""
import asyncio
import base64
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
from aiohttp import web
from livekit import rtc

ROOT = Path(__file__).resolve().parent.parent
WEB, LIVE = 18790, 17880


async def voices(_):
    ids = [v["id"] for v in json.loads((ROOT / "app/voices.json").read_text())]
    return web.json_response({"voices": [{"id": i, "name": i, "capabilities": ["tts"]} for i in ids]})


async def speak(req):
    ws = web.WebSocketResponse()
    await ws.prepare(req)
    async for m in ws:
        e = json.loads(m.data)
        if e["event"] == "flush":
            await ws.send_json({"event": "audio", "audio": base64.b64encode((b"\0\x20" * 50 + b"\0\xe0" * 50) * 240).decode()})
        if e["event"] == "stop":
            await ws.send_json({"event": "finish"})
    return ws


async def think(req):
    asked = (await req.json())["messages"]
    res = web.StreamResponse(headers={"content-type": "text/event-stream"})
    await res.prepare(req)
    for piece in ("[happy]You said ", asked[-1]["content"], ".[/hap", "py] How nice!"):
        d = {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [{"index": 0, "delta": {"role": "assistant", "content": piece}, "finish_reason": None}]}
        await res.write(f"data: {json.dumps(d)}\n\n".encode())
    await res.write(b"data: [DONE]\n\n")
    return res


def stand_in():
    """Runs both stand-ins in a thread and returns their port."""
    up, port = threading.Event(), []

    async def run():
        app = web.Application()
        app.add_routes([web.get("/v1/voices", voices), web.get("/v1/models/{m}", voices), web.get("/v1/tts/stream", speak), web.post("/v1/chat/completions", think)])
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port.append(site._server.sockets[0].getsockname()[1])
        up.set()
        await asyncio.Event().wait()
    threading.Thread(target=lambda: asyncio.run(run()), daemon=True).start()
    up.wait(10)
    return port[0]


async def call(ticket):
    """Joins like the page does, types one message and returns the reply's text and how much sound came."""
    room, listening, text, sound = rtc.Room(), asyncio.Event(), asyncio.Queue(), []

    async def read(reader, _):
        await text.put(await reader.read_all())

    async def hear(track):
        async for e in rtc.AudioStream(track):
            if max(e.frame.data) > 1000:
                sound.append(e.frame.duration)
    tasks = []

    def state(*_):
        for p in room.remote_participants.values():
            if p.attributes.get("lk.agent.state") == "listening":
                listening.set()
    room.on("participant_attributes_changed", state)
    room.on("participant_connected", state)
    room.on("track_subscribed", lambda t, *_: tasks.append(asyncio.create_task(hear(t))))
    room.register_text_stream_handler("lk.transcription", lambda r, who: tasks.append(asyncio.create_task(read(r, who))))
    await room.connect(ticket["url"], ticket["token"])
    state()
    await asyncio.wait_for(listening.wait(), 20)
    await room.local_participant.send_text("good morning", topic="lk.chat")
    said = await asyncio.wait_for(text.get(), 20)
    await asyncio.sleep(.5)
    await room.disconnect()
    return said, sum(sound)


@pytest.mark.parametrize("site", [False, True], ids=["own computer", "website"])
def test_a_typed_call_from_start_to_end(tmp_path, site):
    other = f"http://127.0.0.1:{stand_in()}"
    (tmp_path / "models").mkdir()
    (tmp_path / "models/isnetis.onnx").touch()                    # keeps the app from fetching the real one
    if (ROOT / "data/bin").exists():
        shutil.copytree(ROOT / "data/bin", tmp_path / "bin")
    if not (ROOT / "web/dist/index.html").exists():
        (ROOT / "web/dist").mkdir(parents=True, exist_ok=True)
        (ROOT / "web/dist/index.html").write_text("<html lang=ja>")
    env = {**os.environ, "DATA_DIR": str(tmp_path), "MODELS_DIR": str(tmp_path / "models"), "ENV_FILE": str(tmp_path / ".env"), "PORT": str(WEB), "LIVEKIT_PORT": str(LIVE),
           "ANIWAFFLE_ORIGIN": other, "OPENAI_BASE_URL": other + "/v1", **({"SITE_HOST": "localhost", "SECRET_KEY": "s" * 40} if site else {"ANIWAFFLE_API_KEY": "a", "OPENAI_API_KEY": "o"})}
    for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        env.pop(k, None)
    app = subprocess.Popen([sys.executable, "-m", "app"], cwd=ROOT, env=env)
    cookie = {}
    try:
        end = time.time() + 90
        while True:
            try:
                if site and not cookie:                           # the visitor brings the keys
                    cookie = {"visitor": httpx.post(f"http://localhost:{WEB}/api/settings", json={"aniwaffle": "a", "openai": "o"}, timeout=60).cookies["visitor"]}
                r = httpx.post(f"http://localhost:{WEB}/api/characters/fox-en/call", json={"typing": True}, cookies=cookie, timeout=60)
                break
            except httpx.TransportError:
                assert app.poll() is None and time.time() < end, "the app did not start"
                time.sleep(.3)
        assert r.status_code == 200, r.text
        said, seconds = asyncio.run(call(r.json()))
        assert said.strip() == "[happy]You said good morning.[/happy] How nice!" and seconds > 1
    finally:
        app.terminate()
        assert app.wait(20) is not None
