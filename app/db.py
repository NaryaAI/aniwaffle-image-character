"""SQLite store, one file. The web process writes, always through one lock; app/agent.py only reads."""
import json
import sqlite3
import threading
import time

from . import config

SCHEMA = """
create table if not exists characters(
  id text primary key, created real not null, status text not null, example integer not null default 0, doc text not null, owner text not null default '');
create table if not exists talked(day text primary key, seconds real not null);      -- on a website: all calls together
"""
lock = threading.RLock()
_con = None


def con():
    global _con
    with lock:
        if _con is None:
            config.DATA.mkdir(parents=True, exist_ok=True)
            _con = sqlite3.connect(config.DATA / "app.db", check_same_thread=False, isolation_level=None)
            _con.row_factory = sqlite3.Row
            _con.execute("pragma journal_mode=wal")
            _con.executescript(SCHEMA)
            if "owner" not in [r[1] for r in _con.execute("pragma table_info(characters)")]:      # made by an earlier version
                _con.execute("alter table characters add column owner text not null default ''")
        return _con


def q(sql, *args):
    with lock:
        return [dict(r) for r in con().execute(sql, args).fetchall()]


def one(sql, *args):
    r = q(sql, *args)
    return r[0] if r else None


def run(sql, *args):
    with lock:
        return con().execute(sql, args).rowcount


def add_character(cid, doc, status="queued", example=False, owner=""):
    run("insert into characters(id, created, status, example, doc, owner) values(?,?,?,?,?,?)", cid, time.time(), status, int(example), json.dumps(doc), owner)


def character(cid):
    r = one("select * from characters where id=?", cid)
    if r:
        r["doc"] = json.loads(r["doc"])
    return r


def patch(cid, status=None, **changes):
    """Merge top-level keys into the document. Returns the new document, or None when the character is gone."""
    with lock:
        r = one("select doc from characters where id=?", cid)
        if not r:
            return None
        doc = {**json.loads(r["doc"]), **changes}
        run("update characters set doc=?, status=coalesce(?, status) where id=?", json.dumps(doc), status, cid)
        return doc


def add_to(cid, key, name, value):
    """Set doc[key][name] without losing what other threads wrote there."""
    with lock:
        r = one("select doc from characters where id=?", cid)
        if not r:
            return None
        doc = json.loads(r["doc"])
        doc.setdefault(key, {})[name] = value
        run("update characters set doc=? where id=?", json.dumps(doc), cid)
        return doc
