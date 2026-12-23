"""Settings. The keys live in .env. The settings page writes that file, and every use reads it again, so a new key works at once."""
import contextvars
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DATA_DIR") or ROOT / "data")
MODELS = Path(os.environ.get("MODELS_DIR") or DATA / "models")    # the cut-out model; without it characters stay inside the frame
ENV = Path(os.environ.get("ENV_FILE") or ROOT / ".env")
KEYS = {"aniwaffle": "ANIWAFFLE_API_KEY", "openai": "OPENAI_API_KEY", "deepgram": "DEEPGRAM_API_KEY", "gemini": "GEMINI_API_KEY"}
DEFAULTS = {
    "ANIWAFFLE_ORIGIN": "https://aniwaffle.com",
    "ANIWAFFLE_TTS_MODEL": "waffle:0.1-preview",
    "OPENAI_BASE_URL": "https://api.openai.com/v1",
    "OPENAI_MODEL": "gpt-6-luna",
    "DEEPGRAM_MODEL": "flux-general-multi-v1.5",
}
SITE = [h for h in os.environ.get("SITE_HOST", "").replace(" ", "").split(",") if h]      # set: a public website, see app/visitors.py
MAX_UPLOAD_MB = 20
MAKERS = 2                  # characters being drawn at the same time
visitor = contextvars.ContextVar("visitor", default=None)     # on a website: who asked, with their keys
_lock = threading.Lock()


class Pool(ThreadPoolExecutor):
    """Threads that still know who asked."""
    def submit(self, f, /, *a, **k):
        return super().submit(contextvars.copy_context().run, f, *a, **k)


def _file():
    try:
        lines = ENV.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {}
    found = (re.match(r"\s*(?:export\s+)?(\w+)\s*=\s*(.*?)\s*$", line) for line in lines)
    return {m[1]: re.sub(r"^(['\"])(.*)\1$", r"\2", m[2]) for m in found if m}


def get(name):
    """What .env says, else the environment, else the default. An empty line in .env counts as not set."""
    return _file().get(name) or os.environ.get(name) or DEFAULTS.get(name, "")


def key(service):
    """On a website only the visitor's own keys count, never ones that happen to be set on the server."""
    if SITE:
        return ((visitor.get() or {}).get("keys") or {}).get(service, "")
    return get(KEYS[service])


def thinking():
    """OpenAI's own models answer at once when told not to think first. Other services may not know the setting."""
    return {"reasoning_effort": "none"} if get("OPENAI_MODEL").startswith("gpt-") else {}


def save(values):
    """Write settings into .env and leave every other line as it is. Only this user can read the file."""
    with _lock:
        lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
        for name, value in values.items():
            at = [i for i, line in enumerate(lines) if re.match(rf"\s*(?:export\s+)?{name}\s*=", line)]
            for i in reversed(at[1:]):
                del lines[i]
            if at:
                lines[at[0]] = f"{name}={value}"
            else:
                lines.append(f"{name}={value}")
        ENV.parent.mkdir(parents=True, exist_ok=True)
        part = ENV.with_name(ENV.name + ".part")
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        part.replace(ENV)
