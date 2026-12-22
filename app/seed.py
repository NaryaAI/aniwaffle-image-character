"""Ready-made characters, shipped with the code, so there is someone to talk to before any picture is uploaded.
seed/<key>/ holds one character's pictures plus <lang>.json and a recorded greeting per language; seed/order.json says who
hangs where."""
import hashlib
import json
import shutil

from . import config, db, make


def load():
    seed, wanted = config.ROOT / "seed", set()
    for n, key in enumerate(json.loads((seed / "order.json").read_text())):
        for f in sorted((seed / key).glob("??.json")):
            cid, text = f"{key}-{f.stem}", f.read_text()
            doc = {**json.loads(text), "order": n, "seed": hashlib.sha256(f"{n} {text}".encode()).hexdigest()[:16]}
            wanted.add(cid)
            have = db.character(cid)
            if have and have["doc"].get("seed") == doc["seed"]:
                continue
            make.home(cid).mkdir(parents=True, exist_ok=True)
            for name in (doc["base"], doc["cut"], doc["hello"], *doc["cells"].values()):
                shutil.copy(seed / key / name, make.home(cid) / name)
            if have:
                db.run("update characters set doc=? where id=?", json.dumps(doc), cid)
            else:
                db.add_character(cid, doc, "ready", example=True)
    for c in db.q("select id from characters where example=1"):
        if c["id"] not in wanted:   # no longer shipped
            make.remove(c["id"])
