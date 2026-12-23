"""The page's server. Handlers are plain functions; FastAPI runs them in its thread pool."""
import hashlib
import hmac
import io
import logging
import mimetypes
import os
import re
import secrets
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from . import aniwaffle, brief, checks, config, db, engine, gemini, look, make, seed, visitors

log = logging.getLogger("web")
Image.MAX_IMAGE_PIXELS = 60_000_000
DIST = config.ROOT / "web/dist"
LONGEST, SHORTEST = 1536, 200
HOSTS = {"localhost", "127.0.0.1", "::1"}


@asynccontextmanager
async def lifespan(_):
    db.con()
    seed.load()
    make.start()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=6)


def fail(status, code):
    raise HTTPException(status, code)


@app.middleware("http")
async def frame(req: Request, nxt):
    if req.url.path == "/healthz" or req.url.path.startswith("/inside/"):       # not for browsers: a hosting service, our own worker
        return await nxt(req)
    # The app has no login, so only pages of this computer may talk to it: no other name for this address, no other site.
    # On a website the names are the site's own, and the visitor's cookie says whose keys and characters are meant.
    origin = req.headers.get("origin")
    if req.url.hostname not in (config.SITE or HOSTS) or req.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != req.headers.get("host"):
        return JSONResponse({"code": "origin"}, 403)
    if config.SITE:
        if req.url.hostname != config.SITE[0] and req.method in ("GET", "HEAD") and re.fullmatch(r"/(settings|c/[^/]*)?", req.url.path):
            return RedirectResponse(str(req.url.replace(scheme="https", netloc=config.SITE[0])), 307)      # cookies belong to one name
        config.visitor.set(visitors.enter(req))
    res = await nxt(req)
    live = engine.address()
    if live.endswith(".livekit.cloud"):                     # it sends browsers on to a server near them
        live = "wss://*.livekit.cloud"
    if config.SITE:
        res.headers["Strict-Transport-Security"] = "max-age=31536000"
        if req.url.hostname.endswith(".onrender.com"):      # a temporary address does not belong in search results
            res.headers["X-Robots-Tag"] = "noindex"
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "same-origin"
    res.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
    res.headers["Content-Security-Policy"] = (
        f"default-src 'self'; script-src 'self' blob:; worker-src 'self' blob:; connect-src 'self' {live} {live.replace('ws', 'http', 1)} blob:; "
        "img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
    return res


@app.exception_handler(HTTPException)
async def http_error(_, e):
    return JSONResponse({"code": e.detail}, e.status_code)


@app.exception_handler(aniwaffle.ApiError)
async def upstream_error(_, e):
    log.warning("aniwaffle: %s", e)
    return JSONResponse({"code": "aniwaffle_limit" if e.status in (402, 429) else "aniwaffle"}, 502)


@app.exception_handler(gemini.ModelError)
async def model_error(_, e):
    log.warning("gemini: %s", e)
    return JSONResponse({"code": "gemini"}, 502)


@app.exception_handler(brief.BriefError)
async def brief_error(_, e):
    return JSONResponse({"code": "openai"}, 502)


def need(*services):
    for s in services:
        if not config.key(s):
            fail(409, "key_" + s)


def allow(req, kind):
    """On a website: not too much from one address."""
    if config.SITE and not visitors.allow(kind, visitors.address(req)):
        fail(429, "limit")


# ---- settings ----

def keys():
    """Which keys are set. The keys themselves never leave this server; the page only gets their last letters."""
    return {s: config.key(s)[-4:] if len(config.key(s)) > 12 else "•" * bool(config.key(s)) for s in config.KEYS}


class Keys(BaseModel):
    aniwaffle: str = Field("", max_length=400)
    openai: str = Field("", max_length=400)
    deepgram: str = Field("", max_length=400)
    gemini: str = Field("", max_length=400)


@app.post("/api/settings")
def settings(body: Keys, req: Request, res: Response):
    """Try every key that was filled in and keep the ones that work: in .env, or on a website in the visitor's own cookie."""
    allow(req, "check")
    given = {s: k.strip() for s, k in body.model_dump().items() if k.strip()}
    tried = {s: checks.check(s, k) if k.isprintable() and " " not in k else "refused" for s, k in given.items()}
    good = {config.KEYS[s]: given[s] for s, r in tried.items() if r == "ok"}
    if good and config.SITE:
        who = config.visitor.get()
        who = {**who, "keys": {**who["keys"], **{s: given[s] for s, r in tried.items() if r == "ok"}}}
        if not visitors.remember(res, who):
            fail(400, "failed")
        config.visitor.set(who)
    elif good:
        config.save(good)
        make.after_new_key()
    return {"tried": tried, "keys": keys()}


@app.delete("/api/settings")
def forget(res: Response):
    """A website visitor takes their keys back. Their characters stay theirs until they are deleted."""
    if not config.SITE:
        fail(404, "not_found")
    who = {**config.visitor.get(), "keys": {}}
    visitors.remember(res, who)
    config.visitor.set(who)
    return {"keys": keys()}


# ---- reading ----

def visible(c):
    """On a website visitors see the ready-made characters and their own, nobody else's."""
    return c and (c["example"] or c["owner"] == visitors.me())


def character(cid):
    c = db.character(cid)
    return c if visible(c) else fail(404, "not_found")


def mine(cid):
    c = character(cid)
    return c if not c["example"] else fail(404, "not_found")


def view(c):
    d = c["doc"]
    keep = ("name", "tagline", "greeting", "mood", "hello", "base", "w", "h", "face", "crop", "cells", "total", "openMouth", "cut", "rim", "tint", "letters", "secs", "reason", "error", "voice_hint")
    out = {"id": c["id"], "status": c["status"], "example": bool(c["example"]), **{k: d[k] for k in keep if k in d}}
    if d.get("voice"):
        out["voice"] = {k: d["voice"].get(k) for k in ("id", "name", "kind")}
    if c["status"] == "choose":
        out["people"] = [p["face"] for p in d["people"]]
    return out


def characters(where, *a):
    return [db.character(r["id"]) for r in db.q(f"select id from characters where {where} order by created desc, id", *a)]


@app.get("/api/me")
def me(lang: str = "ja"):
    return {"keys": keys(), "max_mb": config.MAX_UPLOAD_MB,
            "mine": [view(c) for c in characters("example=0 and owner=?", visitors.me()) if c["status"] not in ("rejected", "failed")],
            "examples": [view(c) for c in sorted(characters("example=1 and id like ?", f"%-{lang if lang in look.LANG else 'ja'}"), key=lambda c: c["doc"]["order"])]}


@app.get("/api/characters/{cid}")
def read(cid: str):
    c = character(cid)
    make.go_on(c)
    return view(c)


@app.get("/media/{cid}/{name}")
def media(cid: str, name: str, small: bool = False):
    character(cid)
    f = make.home(cid) / name
    if not re.fullmatch(r"(base|greeting|[a-z-]+)-[0-9a-f]+\.(webp|wav|mp3)", name) or not f.is_file():
        fail(404, "not_found")
    if small and name.startswith(("base-", "cut-")):       # for a wall of many pictures: a tenth of the bytes
        f = make.smaller(f)
    return FileResponse(f, headers={"Cache-Control": "private, max-age=86400, immutable"})   # every new version gets a new name


# ---- making ----

def tidy(raw):
    """Upload -> RGB picture without metadata, upright, at most LONGEST px."""
    try:
        im = Image.open(io.BytesIO(raw), formats=("PNG", "JPEG", "WEBP", "GIF", "BMP", "AVIF"))
        im.seek(0)
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, (242, 238, 230, 255)), im)
        im = im.convert("RGB")
    except Exception:  # noqa: BLE001 - Pillow raises many kinds for broken files
        fail(400, "bad_image")
    if min(im.size) < SHORTEST or max(im.size) / min(im.size) > 4:
        fail(400, "bad_size")
    im.thumbnail((LONGEST, LONGEST), Image.LANCZOS)
    return im


@app.post("/api/characters")
def upload(req: Request, image: UploadFile = File(...), lang: str = Form("ja"), rights: str = Form("")):
    need("gemini", "aniwaffle")
    if rights != "yes":
        fail(400, "rights")
    raw = image.file.read(config.MAX_UPLOAD_MB * 1_048_576 + 1)
    if len(raw) > config.MAX_UPLOAD_MB * 1_048_576:
        fail(413, "too_big")
    im = tidy(raw)
    allow(req, "upload")
    cid = secrets.token_urlsafe(9)
    make.home(cid).mkdir(parents=True)
    im.save(make.home(cid) / "picture.png")
    db.add_character(cid, {"lang": lang if lang in look.LANG else "ja"}, owner=visitors.me())
    make.save_base(cid, im)
    make.to_meet.put(cid)
    return view(db.character(cid))


class Pick(BaseModel):
    index: int = Field(ge=0, le=9)


@app.post("/api/characters/{cid}/choose")
def choose(cid: str, body: Pick):
    with db.lock:
        c = mine(cid)
        if c["status"] != "choose" or body.index >= len(c["doc"]["people"]):
            fail(409, "state")
        db.patch(cid, "queued", an=c["doc"]["people"][body.index])
    make.to_meet.put(cid)
    return view(db.character(cid))


@app.post("/api/characters/{cid}/retry")
def retry(cid: str):
    need("gemini", "aniwaffle")
    with db.lock:
        if mine(cid)["status"] != "failed":
            fail(409, "state")
        db.patch(cid, "queued", error=None)
    make.to_meet.put(cid)
    return view(db.character(cid))


@app.delete("/api/characters/{cid}")
def delete(cid: str):
    mine(cid)
    make.remove(cid)
    return {"ok": True}


# ---- voice ----

@app.get("/api/voices")
def voices():
    """Our picks with a description, then everything else this key can use: the user's own and community voices."""
    need("aniwaffle")
    have, picks = aniwaffle.voices(), [v for v in look.VOICES if v["id"] in aniwaffle.voices()]
    known = {v["id"] for v in picks}
    return {"picks": [{k: v[k] for k in ("id", "name", "en", "ja")} for v in picks], "others": [{"id": i, "name": n} for i, n in have.items() if i not in known]}


@app.get("/api/voices/{voice}/sample")
def sample(voice: str, req: Request, lang: str = "ja"):
    need("aniwaffle")
    if voice not in aniwaffle.voices():
        fail(404, "not_found")
    f = config.DATA / "samples" / f"{hashlib.sha256(voice.encode()).hexdigest()[:16]}-{'en' if lang == 'en' else 'ja'}.wav"
    if not f.exists():
        allow(req, "voice")
        wav = aniwaffle.sample(voice, lang)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(wav)
    return FileResponse(f, media_type="audio/wav")


class VoicePick(BaseModel):
    voice: str = Field(max_length=80)


def use_voice(c, voice, **more):
    """Switch voices and record the greeting again. The next call uses the new voice."""
    copied = config.SITE and c["example"]
    cid = make.adopt(c["id"]) if copied else c["id"]
    db.patch(cid, voice=voice, **more)
    try:
        make.greet(cid)
    except aniwaffle.ApiError:
        make.remove(cid) if copied else db.patch(cid, voice=c["doc"]["voice"])
        raise
    return view(db.character(cid))


def named(cid):
    need("aniwaffle")
    c = character(cid)
    return c if c["doc"].get("name") else fail(409, "state")


@app.post("/api/characters/{cid}/voice")
def set_voice(cid: str, body: VoicePick, req: Request):
    c = named(cid)
    allow(req, "voice")
    if body.voice == (c["doc"].get("designed") or {}).get("id"):
        return use_voice(c, c["doc"]["designed"])
    if body.voice not in aniwaffle.voices():
        fail(404, "not_found")
    return use_voice(c, {"id": body.voice, "name": aniwaffle.voices()[body.voice], "kind": "picked"})


class Design(BaseModel):
    text: str = Field(min_length=2, max_length=300)


drafts = {}                 # (character, who asked) -> the candidates they may listen to and choose from


def candidate(cid, draft):
    return draft if draft in drafts.get((cid, visitors.me()), []) else fail(404, "not_found")


@app.post("/api/characters/{cid}/designs")
def design(cid: str, body: Design, req: Request):
    c = named(cid)
    need("openai")
    allow(req, "voice")
    words = brief.write(body.text)
    if not words:
        fail(400, "voice_refused")
    found = drafts[cid, visitors.me()] = aniwaffle.design(words, c["doc"]["lang"])
    while len(drafts) > 500:
        drafts.pop(next(iter(drafts)))
    return {"drafts": found}


@app.post("/api/characters/{cid}/designs/{draft}/preview")
def preview(cid: str, draft: str):
    """A WAV of the candidate speaking the greeting. Kept on disk, because every new preview costs credits."""
    d = named(cid)["doc"]
    f = config.DATA / "samples" / f"draft-{hashlib.sha256(candidate(cid, draft).encode()).hexdigest()[:16]}.bin"
    if not f.exists():
        wav = aniwaffle.design_preview(draft, d["greeting"])
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(wav)
    return Response(f.read_bytes(), media_type="audio/wav")


@app.post("/api/characters/{cid}/designs/{draft}/use")
def use_design(cid: str, draft: str):
    c = named(cid)
    old = c["doc"].get("designed")
    voice = {"id": aniwaffle.design_save(candidate(cid, draft), f"{c['doc']['name']} · Mezame"), "name": c["doc"]["name"], "kind": "designed"}
    out = use_voice(c, voice, designed=voice)
    if old and old["id"] != voice["id"]:        # one designed voice per character; the replaced one frees its slot
        make.quietly(aniwaffle.delete_voice, old["id"])
    return out


# ---- calls ----

class Ask(BaseModel):
    typing: bool = False
    instead: str = Field("", max_length=80)         # the pass of a try that nobody answered


@app.post("/api/characters/{cid}/call")
def start_call(cid: str, body: Ask, req: Request):
    need("aniwaffle", "openai", *([] if body.typing else ["deepgram"]))
    c, more = named(cid), {}
    if not (config.SITE and c["example"]):
        make.tune(cid)
    elif c["doc"]["voice"]["id"] not in aniwaffle.voices():             # everybody shares this character: change the voice for this call only
        more = {"voice": make.usable(c["doc"]["voice"]["id"])["id"]}
    if not engine.ready(wait=25):
        fail(503, "starting")
    if config.SITE:
        allow(req, "call")
        if visitors.talked_out():
            fail(503, "today")
        more["pass"] = visitors.open_call(body.instead) or fail(503, "busy")
    return JSONResponse({**engine.ticket(cid, body.typing, **more), "pass": more.get("pass", ""), "character": view(db.character(cid))}, headers={"Cache-Control": "no-store"})


def inside(req):
    if not config.SITE or not hmac.compare_digest(req.headers.get("x-inside", ""), os.environ.get("INSIDE") or secrets.token_hex()):
        fail(404, "not_found")


@app.post("/inside/{code}")
def pick_up(code: str, req: Request):
    inside(req)
    return visitors.pick_up(code) or fail(404, "not_found")


@app.delete("/inside/{code}")
def hang_up(code: str, req: Request):
    inside(req)
    visitors.hang_up(code)
    return {"ok": True}


@app.get("/healthz")
def health():
    return {"ok": db.one("select 1 ok")["ok"] == 1}


@app.post("/api/characters/{cid}/spoke")
def spoke(cid: str):
    """Somebody really talks to them: worth drawing every expression."""
    if config.key("gemini"):
        make.want(character(cid)["id"], make.ALL)
    return {"ok": True}


# ---- pages ----

@app.get("/static/{path:path}")
def static(path: str):
    f = (DIST / path).resolve()
    if not f.is_relative_to(DIST.resolve()) or not f.is_file():
        fail(404, "not_found")
    fresh = "public, max-age=31536000, immutable" if re.search(r"-[A-Z0-9]{8}\.(js|css|webp|woff2)$", f.name) else "no-cache"
    return FileResponse(f, media_type=mimetypes.guess_type(f.name)[0], headers={"Cache-Control": fresh})


@app.get("/")
@app.get("/settings")
@app.get("/c/{cid}")
def page(cid: str | None = None):
    html = (DIST / "index.html").read_text(encoding="utf-8")
    if config.SITE:                                         # the page words a few things differently
        html = html.replace("<html ", "<html data-site ", 1)
    return HTMLResponse(html, 200 if not cid or visible(db.character(cid)) else 404, headers={"Cache-Control": "no-cache"})
