"""Only for running the app as a public website (SITE_HOST is set): every visitor brings their own keys.

The keys are encrypted into a cookie, so they are kept by the visitor's browser and not by this server. Here they exist only
in memory, while something is being made or until the worker has taken them for a call. Visitors pay for the models with their own
keys; the site pays for this server and for LiveKit, and that is what the limits are about."""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
from collections import defaultdict, deque

from cryptography.fernet import Fernet, InvalidToken

from . import config, db

COOKIE, COOKIE_DAYS = "visitor", 30
KEEP_DAYS = 7                                             # characters visitors made
CALLS, CALLS_EACH = int(os.environ.get("SITE_CALLS") or 6), 2      # at the same time, and per visitor
MINUTES = int(os.environ.get("SITE_CALL_MINUTES") or 5)           # how long one call may last
A_DAY = int(os.environ.get("SITE_MINUTES") or 600)            # all calls of a day (UTC) together: the LiveKit bill is the site's own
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
        first = _calls.get(instead, {})
        if first.get("id") == who["id"] and "visitor" in first:      # nobody took it yet
            del _calls[instead]
        for p in [p for p, c in _calls.items() if c["until"] < now]:
            _end(p)
        if len(_calls) >= CALLS or sum(c["id"] == who["id"] for c in _calls.values()) >= CALLS_EACH:
            return None
        p = secrets.token_urlsafe(24)
        _calls[p] = {"id": who["id"], "visitor": who, "until": now + 60}     # nobody came: the place is free again after a minute
        return p


def _end(p):
    """The place is free again, and the minutes are counted. A call that nobody took has none."""
    c = _calls.pop(p, None)
    if c and "from" in c:
        db.run("insert into talked values(?,?) on conflict(day) do update set seconds = seconds + excluded.seconds", time.strftime("%Y-%m-%d", time.gmtime()), min(time.time(), c["until"]) - c["from"])


def talked_out():
    """Have today's calls, with those still going on, reached the limit?"""
    with _lock:
        done = db.one("select seconds from talked where day=?", time.strftime("%Y-%m-%d", time.gmtime()))
        return (done["seconds"] if done else 0) + sum(time.time() - c["from"] for c in _calls.values() if "from" in c) >= A_DAY * 60


def pick_up(p):
    with _lock:
        c = _calls.get(p)
        if not c or "visitor" not in c:
            return None
        c["from"] = time.time()
        c["until"] = c["from"] + MINUTES * 60 + 60
        return c.pop("visitor")


def hang_up(p):
    with _lock:
        _end(p)
