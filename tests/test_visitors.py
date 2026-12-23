"""The app as a public website: every visitor's keys and characters are their own."""
import json
import os
import threading
import time

import pytest
from fastapi.testclient import TestClient
from test_app import ALL, DOC, api, aniwaffle, checks, config, db, main, make, send, world  # noqa: F401 - world is a fixture

from app import visitors


@pytest.fixture(autouse=True)
def site(monkeypatch, world):  # noqa: F811
    monkeypatch.setattr(config, "SITE", ["demo.test", "old.test"])
    monkeypatch.setattr(checks, "check", lambda s, k: "refused" if "bad" in k else "ok")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("INSIDE", "between us")
    visitors._seen.clear()
    visitors._calls.clear()
    make.known.clear()
    config.visitor.set(None)


def visitor(with_keys=True, **headers):
    w = TestClient(main.app, base_url="https://demo.test", headers=headers)
    if with_keys:
        assert w.post("/api/settings", json=ALL).status_code == 200
    return w


def example(cid="fox-ja"):
    make.home(cid).mkdir(parents=True, exist_ok=True)
    (make.home(cid) / "base-1.webp").write_bytes(b"x")
    db.add_character(cid, {**DOC, "order": 0, "seed": "s"}, "ready", example=True)
    return cid


def mine(w, **doc):
    cid = send(w).json()["id"]
    db.patch(cid, "ready", **{**DOC, **doc})
    return cid


def test_keys_set_on_the_server_are_never_used_for_visitors():
    assert config.ENV.read_text().count("KEY=") == 4                     # the fixture wrote all four into .env
    w = visitor(with_keys=False)
    assert w.get("/api/me").json()["keys"] == dict.fromkeys(ALL, "")
    assert w.post(f"/api/characters/{example()}/call", json={"typing": True}).json() == {"code": "key_aniwaffle"}


def test_keys_go_into_an_encrypted_cookie_and_nowhere_else():
    before, w = config.ENV.read_text(), visitor(with_keys=False)
    r = w.post("/api/settings", json={**ALL, "gemini": "bad-0123456789"})
    assert r.json()["tried"]["gemini"] == "refused" and r.json()["keys"] == {"aniwaffle": "abcd", "openai": "efgh", "deepgram": "ijkl", "gemini": ""}
    cookie = r.headers["set-cookie"]
    assert all(x in cookie for x in ("HttpOnly", "Secure", "SameSite=strict")) and not any(k in cookie for k in ALL.values())
    assert config.ENV.read_text() == before and not any(k.encode() in f.read_bytes() for k in ALL.values() for f in config.DATA.glob("app.db*"))
    assert w.get("/api/me").json()["keys"]["openai"] == "efgh"
    w.post("/api/settings", json={"gemini": ALL["gemini"]})               # adding one keeps the others
    assert all(w.get("/api/me").json()["keys"].values())
    assert not any(visitor(with_keys=False).get("/api/me").json()["keys"].values())
    assert not any(w.delete("/api/settings").json()["keys"].values()) and not any(w.get("/api/me").json()["keys"].values())


def test_a_changed_cookie_is_worth_nothing():
    w = visitor()
    w.cookies.set("visitor", w.cookies["visitor"][:-6] + "AAAAAA", domain="demo.test")
    assert not any(TestClient(main.app, base_url="https://demo.test", cookies={"visitor": w.cookies["visitor"][:40]}).get("/api/me").json()["keys"].values())


def test_nobody_sees_another_visitors_character():
    a, b = visitor(), visitor()
    cid = mine(a)
    base = a.get(f"/api/characters/{cid}").json()["base"]
    (make.home(cid) / "base-1.webp").write_bytes(b"x")
    assert a.get(f"/media/{cid}/{base}").status_code == 200 and [c["id"] for c in a.get("/api/me").json()["mine"]] == [cid]
    assert b.get("/api/me").json()["mine"] == []
    tries = [b.get(f"/api/characters/{cid}"), b.get(f"/media/{cid}/{base}"), b.get(f"/c/{cid}"), b.delete(f"/api/characters/{cid}"), b.post(f"/api/characters/{cid}/call", json={}),
             b.post(f"/api/characters/{cid}/voice", json={"voice": "v2"}), b.post(f"/api/characters/{cid}/retry")]
    assert {r.status_code for r in tries} == {404} and db.character(cid)


def test_changing_a_ready_made_voice_makes_a_copy_for_that_visitor(monkeypatch):
    monkeypatch.setattr(aniwaffle, "say", lambda *a: b"\0" * 28 + (48000).to_bytes(4, "little") + b"\0" * 12)
    a, cid = visitor(), example()
    new = a.post(f"/api/characters/{cid}/voice", json={"voice": "v2"}).json()
    assert new["id"] != cid and new["voice"]["id"] == "v2" and not new["example"]
    assert db.character(cid)["doc"]["voice"]["id"] == "v1" and visitor().get("/api/me").json()["mine"] == []

    def broken(*a):
        raise aniwaffle.ApiError(500, "", "")
    monkeypatch.setattr(aniwaffle, "say", broken)
    assert a.post(f"/api/characters/{cid}/voice", json={"voice": "v2"}).status_code == 502
    assert len(db.q("select id from characters")) == 2                    # no half-made copy stays behind


def test_background_work_runs_on_the_keys_of_whoever_asked():
    visitor(), send(visitor())
    seen = []

    def worker():
        make.to_meet.get()
        with config.Pool(1) as ex:
            seen.extend([config.key("gemini"), ex.submit(config.key, "gemini").result()])
    t = threading.Thread(target=worker)
    t.start()
    t.join(5)
    assert seen == [ALL["gemini"]] * 2 and config.key("gemini") == ""


def test_the_worker_gets_the_keys_once_and_the_ticket_does_not_show_them():
    w, cid = visitor(), example()
    ticket = w.post(f"/api/characters/{cid}/call", json={"typing": True}).json()
    claims = api.TokenVerifier("local", "s" * 40).verify(ticket["token"])
    job = json.loads(claims.room_config.agents[0].metadata)
    assert not any(k in json.dumps(job) + ticket["token"] for k in ALL.values())
    path, worker = "/inside/" + job["pass"], TestClient(main.app, base_url="http://127.0.0.1:8790", headers={"x-inside": "between us"})
    assert w.post(path).status_code == 404 and w.post(path, headers={"x-inside": "guess"}).status_code == 404
    assert worker.post(path).json()["keys"] == ALL and worker.post(path).status_code == 404


def test_a_second_try_does_not_take_a_second_place():
    w, cid = visitor(), example()
    call = lambda **more: w.post(f"/api/characters/{cid}/call", json={"typing": True, **more})  # noqa: E731
    first, other = call().json()["pass"], call().json()["pass"]
    assert call().status_code == 503                                     # two at a time
    again = call(instead=first)
    assert again.status_code == 200 and first not in visitors._calls and other in visitors._calls
    stranger = visitor()
    assert stranger.post(f"/api/characters/{cid}/call", json={"typing": True, "instead": other}).status_code == 200 and other in visitors._calls
    visitors.pick_up(other)
    assert call(instead=other).status_code == 503                        # a call that is going on keeps its place


def test_the_site_can_be_full_and_calls_free_their_place(monkeypatch):
    monkeypatch.setattr(visitors, "CALLS", 3)
    a, b, cid = visitor(), visitor(), example()
    def ring(w): return w.post(f"/api/characters/{cid}/call", json={"typing": True})  # noqa: E301, E704
    assert [ring(a).status_code for _ in range(3)] == [200, 200, 503]     # two for each visitor
    assert [ring(b).status_code for _ in range(2)] == [200, 503]          # three for the site
    visitors.hang_up(next(iter(visitors._calls)))
    assert ring(b).status_code == 200
    for c in visitors._calls.values():
        c["until"] = 0                                                    # nobody came
    assert ring(b).status_code == 200


def test_the_minutes_of_a_day_are_limited(monkeypatch):
    monkeypatch.setattr(visitors, "A_DAY", 10)
    w, cid = visitor(), example()
    def ring(): return w.post(f"/api/characters/{cid}/call", json={"typing": True}).json()  # noqa: E301, E704
    first, unanswered = ring()["pass"], ring()["pass"]
    visitors.pick_up(first)
    visitors._calls[first]["from"] -= 6 * 60
    visitors.hang_up(first)
    visitors.hang_up(unanswered)
    assert 359 < db.one("select seconds from talked")["seconds"] < 362       # only the call somebody answered
    second = ring()["pass"]
    visitors.pick_up(second)
    visitors._calls[second]["from"] -= 5 * 60                                 # still going on, and already too much
    assert ring() == {"code": "today"}


def test_too_much_from_one_address_is_stopped():
    w = visitor(with_keys=False, **{"cf-connecting-ip": "1.2.3.4"})
    codes = [w.post("/api/settings", json={"openai": f"bad-{i}"}).status_code for i in range(21)]
    assert codes == [200] * 20 + [429] and visitor(with_keys=False).post("/api/settings", json={"openai": "bad"}).status_code == 200


def test_visitors_characters_are_deleted_after_a_week():
    w, cid = visitor(), example()
    old, new = mine(w), mine(w)
    db.run("update characters set created=? where id in (?,?)", time.time() - 7.1 * 86400, old, cid)
    make.sweep()
    assert not db.character(old) and not make.home(old).exists() and db.character(new) and db.character(cid)


def test_only_the_sites_own_names_are_served():
    def get(host, path="/"): return TestClient(main.app, base_url="https://" + host, follow_redirects=False).get(path)  # noqa: E704
    assert get("evil.test").status_code == 403 and get("10.0.0.7:10000", "/healthz").json() == {"ok": True}
    r = get("old.test", "/settings?lang=en")
    assert r.status_code == 307 and r.headers["location"] == "https://demo.test/settings?lang=en"
    assert "<html data-site " in get("demo.test").text and 'content="https://demo.test/static/card.jpg"' in get("demo.test").text


def test_interrupted_characters_wait_for_their_visitor():
    w = visitor()
    cid = send(w).json()["id"]
    make.to_meet.get()
    make.known.clear()                                                    # a restart
    assert visitor().get(f"/api/characters/{cid}").status_code == 404 and make.to_meet.empty()
    w.get(f"/api/characters/{cid}")
    assert make.to_meet.get() == cid and config.key("gemini") == ALL["gemini"]
    config.visitor.set(None)
    db.patch(cid, "drawing", **DOC)
    make.known.clear()
    w.delete("/api/settings")                                             # nobody pays for more drawings: they can talk as they are
    assert w.get(f"/api/characters/{cid}").json()["status"] == "ready" and make.to_draw.empty()


def test_env_is_needed(monkeypatch):
    monkeypatch.delenv("SECRET_KEY")
    from app import __main__ as start
    with pytest.raises(SystemExit, match="SECRET_KEY"):
        start.main()
    assert "SITE_HOST" not in os.environ
