"""From a picture to a character that can be talked to, and then to one whose face moves.

Two lines of work: meeting a character (screening, personality, greeting; seconds) never waits for drawing one
(all face states; half a minute), so the greeting is heard quickly even while other pictures are being drawn.
Drawing is what costs money: everyone gets what speaking needs, and the moods wait until somebody really talks to them.
"""
import logging
import queue
import secrets
import shutil
import threading
import time

from PIL import Image

from . import aniwaffle, config, db, face, gemini, look, poster, visitors

log = logging.getLogger("make")


class Line(queue.Queue):
    """Characters waiting for a worker, together with whoever asked: on a website the work is done with that visitor's keys."""
    def put(self, cid):
        known.add(cid)
        super().put((cid, config.visitor.get()))

    def get(self, *a):
        cid, who = super().get(*a)
        config.visitor.set(who)
        return cid


known = set()                    # everything that was in line since the start
to_meet, to_draw = Line(), Line()
_closer, _pool = {}, config.Pool(12, "closer")   # character -> the exact look at its picture, running in the background
_cuts, _cutter = {}, config.Pool(1, "cutter")     # character -> its cut-out, made one at a time
FACES = ["happy", "surprised", "shy", "sad"]
TRIES = 3
TALK, ALL = 1, 2                # how much of the face is wanted: blink and mouth, or the moods as well
_drawing = set()


def home(cid):
    return config.DATA / "c" / cid


def picture(cid):
    return Image.open(home(cid) / "picture.png").convert("RGB")


def kind_of(state):
    return "eyes" if state == "blink" else "mouth" if state.startswith("mouth") else "face"


def save_cell(cid, name, im):
    f = f"{name}-{int(time.time() * 1000):x}.webp"
    im.save(home(cid) / f, quality=88, alpha_quality=95, method=4, exact=True)
    db.add_to(cid, "cells", name, f)


def greet(cid):
    """Record the greeting in the character's current voice."""
    doc = db.character(cid)["doc"]
    f = f"greeting-{int(time.time() * 1000):x}.wav"
    wav = aniwaffle.say(doc["greeting"], doc["voice"]["id"], doc["mood"])
    if home(cid).exists():
        (home(cid) / f).write_bytes(wav)
        db.patch(cid, hello=f, secs=round((len(wav) - 44) / max(1, int.from_bytes(wav[28:32], "little")), 1))


def who(im, an):
    """The part of the picture around one person, for pictures with several."""
    x0, y0, x1, y1 = an["face"]
    w, h = x1 - x0, y1 - y0
    return im.crop((max(0, x0 - w * 1.2), max(0, y0 - h * .9), min(im.width, x1 + w * 1.2), min(im.height, y1 + h * 5)))


def usable(id):
    """The voice from our list, or its stand-in when this Aniwaffle key cannot use it."""
    v = next(v for v in look.VOICES if v["id"] == id)
    return v if id in aniwaffle.voices() else {"id": v["instead"][0], "name": v["instead"][1]}


def tune(cid):
    """Before a call: make sure the character's voice works with this key. If not, they get the stand-in and greet again."""
    voice = db.character(cid)["doc"]["voice"]
    if voice["id"] in aniwaffle.voices() or voice["kind"] != "default":
        return
    v = usable(voice["id"])
    log.info("%s: this key cannot use the voice %s, using %s", cid, voice["name"], v["name"])
    db.patch(cid, voice={**v, "kind": "stand-in"})
    greet(cid)


def tune_all():
    """The same for everyone, as soon as there is a key: nobody should change their voice in the middle of a call."""
    if config.key("aniwaffle"):
        for c in db.q("select id from characters where doc like '%\"voice\"%'"):
            tune(c["id"])


def after_new_key():
    if not config.SITE:
        _pool.submit(quietly, tune_all)


def adopt(cid):
    """On a website a visitor changes their own copy of a ready-made character, not everybody's. Returns the copy's id."""
    new = secrets.token_urlsafe(9)
    shutil.copytree(home(cid), home(new))
    db.add_character(new, {k: v for k, v in db.character(cid)["doc"].items() if k not in ("order", "seed")}, "ready", owner=visitors.me())
    return new


def introduce(cid, im, lang, minor):
    p = look.persona(im, lang, minor)
    v = usable(p["voice"])
    return dict(name=p["name"][:40], tagline=p["tagline"][:80], persona=p["persona"], greeting=p["greeting"][:200], mood=p["greeting_mood"],
                voice={"id": v["id"], "name": v["name"], "kind": "default"}, voice_hint=p["voice_description"][:200], letters=p["lettering"])


def cut(cid):
    """Start cutting the character out, once. The page works without it and picks it up whenever it is done."""
    with db.lock:
        if cid not in _cuts:
            _cuts[cid] = _cutter.submit(quietly, lambda: poster.cut(picture(cid)))


def stand(cid):
    """Give the character the place on the poster: the cut-out, and one color for the page."""
    cut(cid)
    mask = _cuts[cid].result()
    c = db.character(cid)
    if not c or not c["doc"].get("face") or not home(cid).exists():
        return
    rim = mask and poster.rim(mask, c["doc"]["face"])
    more = {}
    if rim:
        more = {"cut": f"cut-{int(time.time() * 1000):x}.webp", "rim": rim}
        mask.save(home(cid) / more["cut"], quality=82, method=4)
    db.patch(cid, tint=poster.tint(picture(cid), mask if rim else None, c["doc"]["face"]), **more)
    _cuts.pop(cid, None)


def meet(cid):
    """Screen the picture, invent the character and record the greeting. After this the character can be called."""
    c = db.character(cid)
    if not c or c["status"] not in ("queued", "looking"):
        return
    doc, im, t0 = c["doc"], picture(cid), time.time()
    an = doc.get("an")
    db.patch(cid, "looking")
    cut(cid)
    with config.Pool(2) as ex:
        guess = None
        if not an:
            _closer[cid] = _pool.submit(look.screen, im, gemini.LOOK_MODEL)
            guess = ex.submit(introduce, cid, im, doc["lang"], False)   # started early; thrown away if the picture is refused
            reason, people = look.screen(im)
            if reason:
                return reject(cid, reason)
            if len(people) > 1:
                return db.patch(cid, "choose", people=people)
            an = people[0]
        if not doc.get("name"):
            young = an["looks_under_18"]
            info = guess.result() if guess and not young else introduce(cid, who(im, an) if doc.get("people") else im, doc["lang"], young)
            db.patch(cid, an=an, face=an["face"], crop=face.crop_box(an), minor=young, openMouth=bool(an["mouth"] and an["mouth_is_open"]), **info)
        _pool.submit(quietly, stand, cid)
        greet(cid)
    with db.lock:
        c = db.character(cid)
        if not c:
            return
        db.patch(cid, "met", want=max(TALK, c["doc"].get("want", 0)))
    log.info("%s met after %.1fs", cid, time.time() - t0)
    to_draw.put(cid)


def overlap(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    i = max(0, w) * max(0, h)
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def look_closer(cid):
    """The greeting only needed a quick look. Before drawing, take the exact model's boxes, and its word on whether the
    picture may be used at all. Returns False when the picture is refused after all."""
    doc = db.character(cid)["doc"]
    if doc.get("exact"):
        return True
    job = _closer.pop(cid, None) or _pool.submit(look.screen, picture(cid), gemini.LOOK_MODEL)
    try:
        reason, people = job.result(100)
    except Exception as e:  # noqa: BLE001 - the quick boxes work too
        log.warning("%s no exact look: %s", cid, type(e).__name__)
        return True
    if reason and reason != "no_face":
        reject(cid, reason)
        return False
    an = max(people, key=lambda p: overlap(p["face"], doc["face"]), default=None)
    if an and overlap(an["face"], doc["face"]) > .3:
        young = an["looks_under_18"] or doc.get("minor", False)
        db.patch(cid, an=an, face=an["face"], crop=face.crop_box(an), openMouth=bool(an["mouth"] and an["mouth_is_open"]), minor=young, exact=True)
    return True


def want(cid, level):
    with db.lock:
        c = db.character(cid)
        if not c or c["status"] not in ("queued", "looking", "met", "drawing") or c["doc"].get("want", 0) >= level:
            return
        db.patch(cid, want=level)
        if c["status"] in ("met", "drawing"):   # otherwise meet() puts it in line when it is done
            to_draw.put(cid)


def draw(cid):
    """Look closer once, then draw as much as is wanted. One worker per character; it checks for more before it stops."""
    with db.lock:
        c = db.character(cid)
        if not c or c["status"] not in ("met", "drawing") or cid in _drawing:
            return
        _drawing.add(cid)
    try:
        if not look_closer(cid):
            return
        while True:
            with db.lock:
                c = db.character(cid)
                level, drawn = (c["doc"].get("want", ALL), c["doc"].get("drawn", 0)) if c else (0, 0)   # read after look_closer(): it moves the boxes
                if level <= drawn:
                    _drawing.discard(cid)
                    return
                db.patch(cid, "drawing")
            t0 = time.time()
            with config.Pool(8) as ex:
                draw_all(cid, picture(cid), c["doc"]["an"], ex, drawn, level)
            db.patch(cid, "ready" if level == ALL else "met", drawn=level)
            log.info("%s drawn to level %d after %.1fs", cid, level, time.time() - t0)
    finally:
        _drawing.discard(cid)


def draw_all(cid, im, an, ex, drawn, level):
    doc = db.character(cid)["doc"]
    done, shut = doc.get("cells", {}), doc.get("shut", False)
    base = face.crop(im, an)
    eyes = an["eye_on_image_left"] or an["eye_on_image_right"]
    todo = []
    if drawn < TALK:
        todo += (["blink"] if eyes else []) + (["mouth-half", "mouth-wide"] if an["mouth"] else []) + (["mouth-closed"] if an["mouth"] and an["mouth_is_open"] else [])
    if level == ALL and not shut:
        todo += ["surprised"] if an["is_animal_face"] else FACES
    todo = [s for s in todo if (s if s != "mouth-closed" else "mouth-rest") not in done]
    db.patch(cid, total=len(todo) + len(done))
    if an["mouth"] and not an["mouth_is_open"] and "mouth-rest" not in done:
        save_cell(cid, "mouth-rest", face.cell(base, an, "mouth"))
        db.patch(cid, total=len(todo) + len(done) + 1)
    if "blink" in todo and not an["eyes_are_open"]:
        # The picture has closed eyes: open them once, start every other state from that, and use the original as the blink.
        opened = attempt(cid, base, an, "eyes-open")
        todo.remove("blink")
        if opened is None:   # the eyes stay closed; expressions would need open ones
            todo = [s for s in todo if s.startswith("mouth")]
            db.patch(cid, shut=True)
        else:
            save_cell(cid, "blink", face.cell(base, an, "eyes"))
            im = face.paste_back(im, opened, an, "eyes")
            im.save(home(cid) / "picture.png")
            save_base(cid, im)
            base = face.crop(im, an)
            an = {**an, "eyes_are_open": True}
            db.patch(cid, an=an)

    def one(state):
        comp = attempt(cid, base, an, state)
        if comp is not None:
            save_cell(cid, "mouth-rest" if state == "mouth-closed" else state, face.cell(comp, an, kind_of(state)))
    list(ex.map(one, todo))


def attempt(cid, base, an, state):
    """Draw and check, up to TRIES times. A state that never passes is left out; the player works without it."""
    for k in range(TRIES):
        if not home(cid).exists():
            return None
        try:
            comp = face.draw(base, an, state)
            ok, problem = face.check(base, comp, an, state)
        except gemini.ModelError as e:
            ok, problem = False, str(e)[:120]
        if ok:
            return comp
        log.info("%s %s try %d: %s", cid, state, k + 1, problem)
    return None


def save_base(cid, im):
    f = f"base-{int(time.time() * 1000):x}.webp"
    im.save(home(cid) / f, quality=88, method=4)
    db.patch(cid, base=f, w=im.width, h=im.height)


def smaller(f):
    """A 640 px copy of a picture, made on first use and kept next to it."""
    s = f.with_name("small-" + f.name)
    if not s.exists():
        im = Image.open(f)
        im.thumbnail((640, 1280), Image.LANCZOS)
        part = s.with_name(f"{s.name}.{threading.get_ident()}")
        im.save(part, "WEBP", quality=80, method=4)
        part.replace(s)
    return s


def reject(cid, reason):
    """Refused pictures are deleted at once; only the reason is kept so the page can explain it."""
    _closer.pop(cid, None)
    _cuts.pop(cid, None)
    shutil.rmtree(home(cid), ignore_errors=True)
    db.patch(cid, "rejected", reason=reason, base=None, hello=None, cut=None, tint=None, name=None, tagline=None, greeting=None)
    log.info("%s rejected: %s", cid, reason)


def quietly(f, *a):
    try:
        return f(*a)
    except Exception as e:  # noqa: BLE001 - background work must never take the character down
        log.warning("%s%r: %s", f.__name__, a, e)


def remove(cid):
    """Delete a character: files, database row, and the voice designed for them."""
    c = db.character(cid)
    db.run("delete from characters where id=?", cid)
    _closer.pop(cid, None)
    _cuts.pop(cid, None)
    shutil.rmtree(home(cid), ignore_errors=True)
    known.discard(cid)
    if c and c["doc"].get("designed") and config.key("aniwaffle"):     # a website has no key when it cleans up; the voice stays in the visitor's account
        quietly(aniwaffle.delete_voice, c["doc"]["designed"]["id"])


def _worker(line, step):
    while True:
        cid = line.get()
        try:
            step(cid)
        except Exception as e:  # noqa: BLE001
            log.exception("%s failed", cid)
            # A character that can already talk stays usable without the rest of its expressions.
            db.patch(cid, "ready" if step is draw else "failed", error=type(e).__name__)
        finally:
            line.task_done()


UNFINISHED = ("queued", "looking", "met", "drawing")


def go_on(c):
    """Pick up a character that a restart interrupted."""
    if c["status"] in UNFINISHED and c["id"] not in known and config.key("gemini"):
        (to_draw if c["status"] in ("met", "drawing") else to_meet).put(c["id"])


def sweep():
    """Throw away old voice candidates, and on a website everything visitors made more than KEEP_DAYS ago."""
    for f in (config.DATA / "samples").glob("draft-*"):
        if f.stat().st_mtime < time.time() - 86400:
            f.unlink(missing_ok=True)
    if config.SITE:
        visitors.forget_old()
        for c in db.q("select id from characters where example=0 and created<?", time.time() - visitors.KEEP_DAYS * 86400):
            remove(c["id"])


def _sweep():
    while True:
        quietly(sweep)
        time.sleep(1800)


def start():
    for line, step, n in ((to_meet, meet, 6), (to_draw, draw, config.MAKERS)):
        for _ in range(n):
            threading.Thread(target=_worker, args=(line, step), daemon=True).start()
    after_new_key()
    if not config.SITE:             # a website has no keys until the visitor is back
        for c in db.q(f"select id, status from characters where status in {UNFINISHED} order by created"):
            go_on(c)
    threading.Thread(target=_sweep, daemon=True).start()
    for c in db.q("select id, doc from characters where example=0 and status in ('met','drawing','ready') order by created"):
        if '"tint"' not in c["doc"]:
            _pool.submit(quietly, stand, c["id"])
