"""Offline tests of the page's server and the character maker. No model and no network is touched."""
import io
import json
import os
import tempfile
import time

TMP = tempfile.mkdtemp()
os.environ.update(DATA_DIR=TMP, MODELS_DIR=tempfile.mkdtemp(), ENV_FILE=TMP + "/.env", LIVEKIT_API_KEY="local", LIVEKIT_API_SECRET="s" * 40)
for k in ("ANIWAFFLE_API_KEY", "OPENAI_API_KEY", "DEEPGRAM_API_KEY", "GEMINI_API_KEY", "LIVEKIT_URL"):
    os.environ.pop(k, None)
import pytest
from fastapi.testclient import TestClient
from livekit import api
from PIL import Image, ImageDraw

from app import aniwaffle, brief, checks, config, db, engine, gemini, main, make, poster, seed

DOC = {"lang": "en", "name": "Ann", "persona": "p", "greeting": "hi", "mood": "happy", "voice": {"id": "v1", "name": "V", "kind": "default"}, "base": "base-1.webp", "w": 400, "h": 500}
ALL = {"aniwaffle": "aw-0123456789abcd", "openai": "sk-0123456789efgh", "deepgram": "dg-0123456789ijkl", "gemini": "gm-0123456789mnop"}


@pytest.fixture(autouse=True)
def world(monkeypatch):
    monkeypatch.setattr(make, "start", lambda: None)
    monkeypatch.setattr(make, "after_new_key", lambda: None)
    monkeypatch.setattr(aniwaffle, "voices", lambda: {"v1": "V", "v2": "W"})
    monkeypatch.setattr(engine, "ready", lambda wait=0: True)
    db.run("delete from characters")
    for line in (make.to_meet, make.to_draw):
        while not line.empty():
            line.get()
    keys(**ALL)


def keys(**k):
    config.ENV.write_text("".join(f"{config.KEYS[s]}={v}\n" for s, v in k.items()))


@pytest.fixture
def web():
    return TestClient(main.app, base_url="http://localhost:8790")


def png(size=(400, 500), mode="RGB"):
    return png_of(Image.new(mode, size, (200, 40, 40) if mode == "RGB" else (200, 40, 40, 0)))


def png_of(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def send(web, raw=None, rights="yes"):
    return web.post("/api/characters", files={"image": ("a.png", png() if raw is None else raw)}, data={"lang": "ja", "rights": rights})


def ready(web, **doc):
    cid = send(web).json()["id"]
    db.patch(cid, "ready", **{**DOC, **doc})
    return cid


# ---- keys ----

def test_only_working_keys_are_kept_and_never_shown(web, monkeypatch):
    config.ENV.write_text("# mine\nOPENAI_MODEL=other\nOPENAI_API_KEY=sk-old-old-old-old\n")
    monkeypatch.setattr(checks, "check", lambda service, key: "ok" if key.startswith("good") else "refused")
    r = web.post("/api/settings", json={"openai": " good-new-key-1234 ", "gemini": "bad", "deepgram": "good but broken"}).json()
    assert r["tried"] == {"openai": "ok", "gemini": "refused", "deepgram": "refused"}
    assert r["keys"] == {"aniwaffle": "", "openai": "1234", "deepgram": "", "gemini": ""}
    assert config.ENV.read_text() == "# mine\nOPENAI_MODEL=other\nOPENAI_API_KEY=good-new-key-1234\n"
    assert config.ENV.stat().st_mode & 0o077 == 0
    assert "good-new" not in web.get("/api/me").text


def test_env_file_forms_and_order(monkeypatch):
    config.ENV.write_text("export OPENAI_API_KEY='from file'\nDEEPGRAM_API_KEY=\n")
    monkeypatch.setenv("OPENAI_API_KEY", "from environment")
    monkeypatch.setenv("DEEPGRAM_API_KEY", "from environment")
    assert config.key("openai") == "from file" and config.key("deepgram") == "from environment" and config.key("gemini") == ""
    assert config.get("OPENAI_MODEL") == config.DEFAULTS["OPENAI_MODEL"]


def test_each_step_asks_for_the_keys_it_needs(web):
    cid = ready(web)
    ask = lambda typing: web.post(f"/api/characters/{cid}/call", json={"typing": typing}).json()
    keys()
    assert send(web).json() == {"code": "key_gemini"} and ask(True) == {"code": "key_aniwaffle"}
    keys(aniwaffle=ALL["aniwaffle"])
    assert ask(True) == {"code": "key_openai"}
    keys(aniwaffle=ALL["aniwaffle"], openai=ALL["openai"])
    assert ask(False) == {"code": "key_deepgram"} and "token" in ask(True)


def test_only_pages_of_this_computer_are_served(web):
    assert web.post("/api/settings", json={}, headers={"origin": "https://evil.example"}).json() == {"code": "origin"}
    assert web.post("/api/settings", json={}, headers={"origin": "http://localhost:8790"}).status_code == 200
    assert TestClient(main.app, base_url="http://evil.example:8790").get("/api/me").status_code == 403      # another name for this address
    assert TestClient(main.app, base_url="http://127.0.0.1:8790").get("/api/me").status_code == 200


# ---- calls ----

def test_the_ticket_opens_one_room_and_calls_the_character(web):
    cid = ready(web)
    a, b = (web.post(f"/api/characters/{cid}/call", json={"typing": t}).json() for t in (False, True))
    a, b = (api.TokenVerifier("local", "s" * 40).verify(x["token"]) for x in (a, b))
    assert a.video.room != b.video.room and a.video.room_join and not a.video.room_admin
    job = a.room_config.agents[0]
    assert job.agent_name == "character" and json.loads(job.metadata) == {"character": cid, "typing": False}


def test_a_voice_this_key_cannot_use_is_replaced_before_the_call(web, monkeypatch):
    said = []
    monkeypatch.setattr(make, "greet", said.append)
    monkeypatch.setattr(make.look, "VOICES", [{"id": "gone", "name": "Gone", "instead": ["v2", "W"]}])
    a, b = ready(web, voice={"id": "gone", "name": "Gone", "kind": "default"}), ready(web)
    make.tune_all()
    assert db.character(a)["doc"]["voice"] == {"id": "v2", "name": "W", "kind": "stand-in"} and db.character(b)["doc"]["voice"]["id"] == "v1" and said == [a]


def test_a_voice_description_is_checked_before_it_is_designed(web, monkeypatch):
    asked = []
    monkeypatch.setattr(aniwaffle, "design", lambda words, lang: asked.append(words) or ["d1"])
    monkeypatch.setattr(brief, "write", lambda text: None if "child" in text else "a calm low voice")
    cid = ready(web)
    assert web.post(f"/api/characters/{cid}/designs", json={"text": "a child"}).json() == {"code": "voice_refused"} and not asked
    assert web.post(f"/api/characters/{cid}/designs", json={"text": "low"}).json() == {"drafts": ["d1"]} and asked == ["a calm low voice"]
    keys(aniwaffle=ALL["aniwaffle"])
    assert web.post(f"/api/characters/{cid}/designs", json={"text": "low"}).json() == {"code": "key_openai"}


def test_voice_must_be_one_this_key_can_use(web, monkeypatch):
    monkeypatch.setattr(make, "greet", lambda cid: None)
    cid = ready(web)
    assert web.post(f"/api/characters/{cid}/voice", json={"voice": "nobody"}).status_code == 404
    assert web.post(f"/api/characters/{cid}/voice", json={"voice": "v2"}).json()["voice"] == {"id": "v2", "name": "W", "kind": "picked"}
    assert web.post(f"/api/characters/{cid}/designs/vd_x/use").status_code == 404

    def broke(cid):
        raise aniwaffle.ApiError(402, "insufficient_credit", "")
    monkeypatch.setattr(make, "greet", broke)
    assert web.post(f"/api/characters/{cid}/voice", json={"voice": "v1"}).json() == {"code": "aniwaffle_limit"} and db.character(cid)["doc"]["voice"]["id"] == "v2"


# ---- pictures ----

def test_upload_needs_rights_and_a_real_picture(web):
    assert send(web, rights="").json() == {"code": "rights"}
    assert send(web, b"not a picture").json() == {"code": "bad_image"}
    assert send(web, png((100, 100))).json() == {"code": "bad_size"}
    assert send(web, png((300, 1500))).json() == {"code": "bad_size"}
    r = send(web)
    assert r.status_code == 200 and r.json()["status"] == "queued" and make.to_meet.get() == r.json()["id"]


def test_transparent_pictures_get_a_light_background():
    assert min(main.tidy(png(mode="RGBA")).getpixel((5, 5))) > 220


def test_media_names_cannot_leave_the_folder(web):
    cid = ready(web)
    for n in ("picture.png", "..%2f..%2fapp.db", "..%2f..%2f.env", "greeting.wav"):
        assert web.get(f"/media/{cid}/{n}").status_code == 404
    assert web.get("/static/..%2f..%2f..%2f.env").status_code == 404


def test_refused_picture_is_deleted_at_once(web):
    cid = send(web).json()["id"]
    make.reject(cid, "photo")
    assert not make.home(cid).exists() and web.get(f"/api/characters/{cid}").json()["reason"] == "photo"
    assert web.get("/api/me").json()["mine"] == []


def test_delete_removes_files_and_the_designed_voice(web, monkeypatch):
    gone = []
    monkeypatch.setattr(aniwaffle, "delete_voice", gone.append)
    cid = ready(web, designed={"id": "vd1", "name": "Ann", "kind": "designed"})
    assert web.delete(f"/api/characters/{cid}").status_code == 200
    assert gone == ["vd1"] and not make.home(cid).exists() and web.get(f"/api/characters/{cid}").status_code == 404


def test_slow_or_failed_answers_get_a_second_attempt():
    n = []

    def job(first_does):
        n.append(1)
        return first_does() if len(n) == 1 else "second"

    def fail():
        raise gemini.ModelError("down")
    t = time.monotonic()
    assert gemini.first(lambda: job(lambda: time.sleep(1.5) or "first"), .1) == "second" and time.monotonic() - t < 1
    n.clear()
    assert gemini.first(lambda: job(fail), 5) == "second" and time.monotonic() - t < 1
    n.clear()
    assert gemini.first(lambda: job(lambda: "first"), 5) == "first" and len(n) == 1
    with pytest.raises(gemini.ModelError):
        gemini.first(fail, .1)


PERSON = {"face": [100, 100, 200, 200], "eye_on_image_left": [110, 130, 130, 140], "eye_on_image_right": [160, 130, 180, 140], "mouth": [130, 170, 160, 180],
          "mouth_is_open": False, "eyes_are_open": True, "is_animal_face": False, "looks_under_18": False}


def test_exact_look_corrects_boxes_and_can_still_refuse(web, monkeypatch):
    answer = {}
    monkeypatch.setattr(make.look, "screen", lambda im, model=None: answer["is"])
    cid = ready(web, an=PERSON, face=PERSON["face"], crop=[150, 150, 80])
    better = {**PERSON, "face": [104, 100, 204, 204], "looks_under_18": True}
    answer["is"] = (None, [{**PERSON, "face": [300, 300, 390, 390]}, better])
    assert make.look_closer(cid)
    d = db.character(cid)["doc"]
    assert d["face"] == better["face"] and d["minor"] and d["exact"]
    answer["is"] = ("no_face", [])                       # the exact model finding nobody does not undo the quick look
    db.patch(cid, exact=False)
    assert make.look_closer(cid) and db.character(cid)["doc"]["face"] == better["face"]
    answer["is"] = ("sexual", [better])
    db.patch(cid, exact=False)
    assert not make.look_closer(cid)
    assert web.get(f"/api/characters/{cid}").json()["reason"] == "sexual" and not make.home(cid).exists()
    assert web.post(f"/api/characters/{cid}/call", json={}).status_code == 409


# ---- drawing ----

@pytest.fixture
def pencil(monkeypatch):
    """Records what gets drawn, without drawing."""
    made = []
    monkeypatch.setattr(make, "look_closer", lambda cid: True)
    monkeypatch.setattr(make.face, "crop", lambda im, an: im)
    monkeypatch.setattr(make.face, "cell", lambda im, an, kind: im)
    monkeypatch.setattr(make, "attempt", lambda cid, base, an, state: made.append(state) or base)
    return made


EYES = {"eye_on_image_left": [1, 1, 2, 2], "eye_on_image_right": None, "mouth": [1, 1, 2, 2], "mouth_is_open": False, "eyes_are_open": True, "is_animal_face": False}


def test_moods_are_drawn_only_once_somebody_talks(web, pencil):
    cid = ready(web, an=EYES, want=make.TALK)
    db.patch(cid, "met")
    make.draw(cid)
    assert sorted(pencil) == ["blink", "mouth-half", "mouth-wide"] and db.character(cid)["status"] == "met"
    pencil.clear()
    web.post(f"/api/characters/{cid}/spoke")
    make.draw(make.to_draw.get())
    c = db.character(cid)
    assert sorted(pencil) == sorted(make.FACES) and c["status"] == "ready" and len(c["doc"]["cells"]) == 8
    web.post(f"/api/characters/{cid}/spoke")
    assert make.to_draw.empty()


def test_meeting_leads_to_drawing_and_talking_early_is_remembered(web, pencil, monkeypatch):
    monkeypatch.setattr(make.look, "screen", lambda im, model=None: (None, [{**EYES, "face": [1, 1, 9, 9], "looks_under_18": False}]))
    monkeypatch.setattr(make, "introduce", lambda *a: {k: DOC[k] for k in ("name", "persona", "greeting", "mood", "voice")})
    monkeypatch.setattr(make.face, "crop_box", lambda an: [5, 5, 5])
    monkeypatch.setattr(make, "greet", lambda cid: make.want(cid, make.ALL))     # they talk before the greeting is recorded
    cid = send(web).json()["id"]
    make.meet(cid)
    assert make.to_draw.get() == cid and make.to_draw.empty()
    make.draw(cid)
    assert len(pencil) == 7 and db.character(cid)["status"] == "ready"


# ---- the poster ----

def person(color=(30, 60, 200), top=100):
    """A picture of a head (60 px wide face) on shoulders, and its mask."""
    im, mask = Image.new("RGB", (400, 500), (230, 230, 230)), Image.new("L", (400, 500), 0)
    for a, c in ((im, color), (mask, 255)):
        d = ImageDraw.Draw(a)
        d.rectangle((160, top, 240, 260), fill=c)
        d.rectangle((80, 260, 320, 500), fill=c)
    return im, mask


FACE = [170, 140, 230, 230]


def test_outline_and_color_come_from_the_character_not_the_background():
    im, mask = person()
    assert poster.rim(mask, FACE) == {"top": 100, "cut": False}
    assert poster.rim(person(top=0)[1], FACE)["cut"]                    # the picture ends in the middle of the head
    assert poster.rim(Image.new("L", im.size, 0), FACE) is None and poster.rim(Image.new("L", im.size, 255), FACE) is None
    assert 250 < poster.tint(im, mask, FACE)[2] < 275
    assert poster.tint(person((60, 60, 60))[0], mask, FACE)[1] == 0     # no color of their own: black and white


def test_cut_out_joins_later_and_its_failure_changes_nothing_else(web, monkeypatch):
    im, mask = person()
    cid = send(web, png_of(im)).json()["id"]
    db.patch(cid, "met", face=FACE, **DOC)
    monkeypatch.setattr(poster, "cut", lambda im: mask)
    make.stand(cid)
    c = web.get(f"/api/characters/{cid}").json()
    assert c["status"] == "met" and c["rim"]["top"] == 100 and c["tint"][1] > .1 and web.get(f"/media/{cid}/{c['cut']}").status_code == 200
    broken = send(web, png_of(im)).json()["id"]
    db.patch(broken, "met", face=FACE, **DOC)

    def stopped(im):
        raise RuntimeError("out of memory")
    monkeypatch.setattr(poster, "cut", stopped)
    make.stand(broken)
    c = web.get(f"/api/characters/{broken}").json()
    assert c["status"] == "met" and "cut" not in c and len(c["tint"]) == 3


# ---- the ready-made characters ----

def test_ready_made_characters_are_complete(web):
    keys()
    seed.load()
    order = json.loads((config.ROOT / "seed/order.json").read_text())
    for lang in ("en", "ja"):
        shown = web.get(f"/api/me?lang={lang}").json()["examples"]
        assert [x["id"] for x in shown] == [f"{k}-{lang}" for k in order] and len({x["name"] for x in shown}) == len(shown)
        for x in shown:
            assert x["example"] and x["greeting"] and x["tagline"] and x["rim"] and len(x["tint"]) == 3 and x["letters"] in ("serif", "block", "pop") and x["secs"] > 1
            assert all(web.get(f"/media/{x['id']}/{f}").status_code == 200 for f in (x["base"], x["cut"], x["hello"], *x["cells"].values()))
            assert any(v["id"] == x["voice"]["id"] for v in make.look.VOICES)
    big, small = (web.get(f"/media/{order[0]}-ja/{db.character(order[0] + '-ja')['doc']['base']}{q}").content for q in ("", "?small=1"))
    assert Image.open(io.BytesIO(small)).width == 640 and len(small) < len(big) * .7
    assert web.delete(f"/api/characters/{order[0]}-ja").status_code == 404
