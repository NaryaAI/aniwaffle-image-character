"""python -m app: starts the LiveKit server, the conversation worker and the page, and stops them together."""
import hashlib
import io
import logging
import os
import platform
import secrets
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import zipfile

import uvicorn

from . import config, engine

log = logging.getLogger("start")
LIVEKIT = "1.14.1"
SUMS = {            # the project publishes no macOS build; there it comes from Homebrew
    "linux_amd64.tar.gz": "29343c0fec9fd0ef87e68fd339eb7aae4b8c9c22217db7b5695bb0290f91eb54",
    "linux_arm64.tar.gz": "b1c0e69aee187f43b31bf819abd269458a1d592cea10a6b2e7b839739740d21b",
    "windows_amd64.zip": "e97e314cde8907ed0a99aebca43f569f9e1ddb0a04e995c37bd04c4acf202734",
    "windows_arm64.zip": "856c0f35332630ea1ab067824a9e35b64c61b065c573bfc51ecdf87fc6960dca",
}
CUTTER = "https://huggingface.co/skytnt/anime-seg/resolve/main/isnetis.onnx", "f15622d853e8260172812b657053460e20806f04b9e05147d49af7bed31a6e99"
children, stopping = {}, threading.Event()


def fetch(url, sha256):
    with urllib.request.urlopen(url, timeout=60) as r:
        raw = r.read()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise RuntimeError(f"{url} is not the file we expected")
    return raw


def livekit():
    """The path of livekit-server: installed, downloaded earlier, or downloaded now."""
    name = "livekit-server" + (".exe" if os.name == "nt" else "")
    ours = config.DATA / "bin" / f"{LIVEKIT}-{name}"
    if ours.exists():
        return str(ours)
    if shutil.which(name):
        return shutil.which(name)
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine().lower())
    kind = f"{platform.system().lower()}_{arch}" + (".zip" if os.name == "nt" else ".tar.gz")
    if kind not in SUMS:
        sys.exit("Please install the LiveKit server first:\n\n    brew install livekit\n\nor start the app with Docker: docker compose up")
    print(f"Downloading the LiveKit server {LIVEKIT} (once)…", flush=True)
    raw = io.BytesIO(fetch(f"https://github.com/livekit/livekit/releases/download/v{LIVEKIT}/livekit_{LIVEKIT}_{kind}", SUMS[kind]))
    binary = zipfile.ZipFile(raw).read(name) if kind.endswith(".zip") else tarfile.open(fileobj=raw).extractfile(name).read()
    ours.parent.mkdir(parents=True, exist_ok=True)
    part = ours.with_name(ours.name + ".part")
    part.write_bytes(binary)
    part.chmod(0o755)
    part.replace(ours)
    return str(ours)


def cutter():
    """The model that cuts characters out of their picture. Everything works without it, so it may arrive later."""
    f = config.MODELS / "isnetis.onnx"
    if f.exists():
        return
    try:
        raw = fetch(*CUTTER)
        f.parent.mkdir(parents=True, exist_ok=True)
        part = f.with_name(f.name + ".part")
        part.write_bytes(raw)
        part.replace(f)
        log.info("the cut-out model is ready")
    except Exception as e:  # noqa: BLE001
        log.warning("no cut-out model, uploaded characters stay inside their frame: %s", e)


def keep(name, command):
    """Run a child process and start it again when it dies."""
    def loop():
        while not stopping.is_set():
            t0 = time.time()
            children[name] = subprocess.Popen(command, cwd=config.ROOT, start_new_session=True)
            code = children[name].wait()
            if not stopping.is_set():
                log.warning("%s stopped (%s), starting it again", name, code)
                stopping.wait(1 if time.time() - t0 > 10 else 5)
    threading.Thread(target=loop, daemon=True).start()


def stop():
    stopping.set()
    for p in children.values():
        if p.poll() is None:
            p.terminate()
    for p in children.values():
        try:
            p.wait(6)
        except subprocess.TimeoutExpired:
            p.kill()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    host, port = os.environ.get("HOST", "127.0.0.1"), engine.PAGE
    if config.SITE and not os.environ.get("SECRET_KEY"):
        sys.exit("SITE_HOST makes this a public website. It also needs SECRET_KEY, any long random text, to encrypt the visitors' cookies.")
    os.environ["INSIDE"] = secrets.token_hex(32)          # lets the worker ask the page's server for a caller's keys
    if not (config.ROOT / "web/dist/index.html").exists():
        sys.exit("The page is not built yet. Run ./run.sh, or: cd web && npm ci && npm run build")
    for p in (port, engine.PORT, engine.PORT + 1):
        if engine.taken(host, p):
            sys.exit(f"Port {p} is in use. Is the app already running? Otherwise choose others with PORT and LIVEKIT_PORT.")
    if not os.environ.get("LIVEKIT_URL"):           # a server of our own, with keys that live as long as this run
        os.environ.update(LIVEKIT_URL=f"ws://127.0.0.1:{engine.PORT}", LIVEKIT_API_KEY="local", LIVEKIT_API_SECRET=secrets.token_hex(32))
        os.environ["LIVEKIT_CONFIG"] = engine.server_config(host)
        keep("livekit-server", [livekit()])
    os.environ.setdefault("LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE", "0")      # 450 MB for a turn detector we do not use: Deepgram has its own
    keep("agent", [sys.executable, "-m", "livekit.agents", "start", "app/agent.py", "--log-level", os.environ.get("LOG_LEVEL") or "ERROR", "--log-format", "colored"])
    threading.Thread(target=cutter, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print(f"\n    Aniwaffle Image Character is starting: http://{config.SITE[0] if config.SITE else f'localhost:{port}'}\n", flush=True)
    try:
        uvicorn.run("app.main:app", host=host, port=port, log_level="warning")
    finally:
        stop()


if __name__ == "__main__":
    main()
