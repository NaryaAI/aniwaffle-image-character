"""Only for running the app as a public website (SITE_HOST is set): every visitor brings their own keys.

The keys are encrypted into a cookie, so they are kept by the visitor's browser and not by this server. Here they exist only
in memory, while something is being made or until the worker has taken them for a call. Limits protect the server, not a budget."""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
from collections import defaultdict, deque

from cryptography.fernet import Fernet, InvalidToken

from . import config

COOKIE, COOKIE_DAYS = "visitor", 30
KEEP_DAYS = 7                                             # characters visitors made
CALLS, CALLS_EACH, MINUTES = int(os.environ.get("SITE_CALLS") or 6), 2, 15      # at the same time, per visitor, and how long one lasts
RATES = {"upload": (10, 86400), "check": (20, 3600), "voice": (40, 3600), "call": (40, 3600)}      # per address: how many in how many seconds
_lock, _seen, _calls = threading.Lock(), defaultdict(deque), {}


def _box():
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(os.environ["SECRET_KEY"].encode()).digest()))


def enter(req):
    """Who is asking: the visitor from the cookie, or somebody new without keys."""
    try:
        return json.loads(_box().decrypt(req.cookies.get(COOKIE, "").encode(), ttl=COOKIE_DAYS * 86400))
    except (InvalidToken, ValueError):
        return {"id": secrets.token_urlsafe(12), "keys": {}}


def remember(res, visitor):
    """Hand the visitor back to their browser. Scripts on the page cannot read this cookie."""
    token = _box().encrypt(json.dumps(visitor).encode()).decode()
    if len(token) > 3800:                                 # browsers drop larger cookies without a word
        return False
    res.set_cookie(COOKIE, token, max_age=COOKIE_DAYS * 86400, httponly=True, secure=True, samesite="strict")
    return True


def me():
    """The owner written next to a character. On your own computer there is only one, without a name."""
    return config.visitor.get()["id"] if config.SITE else ""


def address(req):
    return req.headers.get("cf-connecting-ip") or req.headers.get("x-forwarded-for", "").split(",")[0].strip() or (req.client.host if req.client else "")


def allow(kind, who):
    many, span = RATES[kind]
    with _lock:
        times, now = _seen[kind, who], time.time()
        while times and times[0] < now - span:
            times.popleft()
        if len(times) >= many:
            return False
        times.append(now)
        return True


def forget_old():
    with _lock:
        for k in [k for k, times in _seen.items() if not times or times[-1] < time.time() - 86400]:
            del _seen[k]


# ---- calls: the page gets a ticket, the worker exchanges the pass in it for the visitor's keys ----

def open_call(instead=""):
    """A pass for one call, or None when the site or this visitor has enough of them. A second try gives the first one's place back."""
    who, now = config.visitor.get(), time.time()
    with _lock:
        if _calls.get(instead, {}).get("id") == who["id"]:
            del _calls[instead]
        for p in [p for p, c in _calls.items() if c["until"] < now]:
            del _calls[p]
        if len(_calls) >= CALLS or sum(c["id"] == who["id"] for c in _calls.values()) >= CALLS_EACH:
            return None
        p = secrets.token_urlsafe(24)
        _calls[p] = {"id": who["id"], "visitor": who, "until": now + 60}     # nobody came: the place is free again after a minute
        return p


def pick_up(p):
    with _lock:
        c = _calls.get(p)
        if not c or "visitor" not in c:
            return None
        c["until"] = time.time() + MINUTES * 60 + 60
        return c.pop("visitor")


def hang_up(p):
    with _lock:
        _calls.pop(p, None)
