import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from functools import lru_cache

from advisor import advise, model
from ledger import ROOT, analyse, ingest, policies, rows

USERS = {x["user_id"]: x for x in rows(ROOT / "users.csv")}


def allowed(uid, key, firm):
    u = USERS[uid]
    controller = u["role"] == "controller"
    assigned = controller or key in u["assigned_firms"].split(",")
    return assigned and (
        firm["sensitivity_tier"] == "standard"
        or (controller and u["can_access_restricted"] == "true")
    )


def stamp():
    return datetime.now(UTC).isoformat(timespec="seconds")


def fingerprint():
    h = hashlib.sha256(model().encode())
    for path in sorted(
        [*ROOT.rglob("*"), *ROOT.parent.glob("*.py"), ROOT.parent / "labels.json"]
    ):
        if path.is_file():
            h.update(path.read_bytes())
    return h.hexdigest()


class Store:
    # Single-process local server. Serialize mutations, including snapshot swaps.
    def __init__(self, path="close.db"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS state(version TEXT PRIMARY KEY, event INTEGER, score TEXT);
        CREATE TABLE IF NOT EXISTS queue(version TEXT, firm TEXT, id TEXT, item TEXT,
            status TEXT DEFAULT 'Pending', rev INTEGER DEFAULT 0, PRIMARY KEY(version,firm,id));
        CREATE TABLE IF NOT EXISTS audit(version TEXT, firm TEXT, id TEXT, actor TEXT,
            at TEXT, decision TEXT, reason TEXT, proposal TEXT, rev INTEGER);
        """)
        self.v = fingerprint()
        self.db.execute("INSERT OR IGNORE INTO state VALUES (?,0,NULL)", (self.v,))
        row = self.db.execute(
            "SELECT * FROM state WHERE version=?", (self.v,)
        ).fetchone()
        self.event = bool(row["event"])
        self.books = self.build(self.event)
        self.db.commit()
        self.generation = self.data_version()

    def data_version(self):
        return self.db.execute("PRAGMA data_version").fetchone()[0]

    def refresh(self):
        # The CLI can update the persisted score while this server runs.
        current = self.data_version()
        if current != self.generation:
            self.generation = current
            self.view.cache_clear()

    def build(self, event):
        books = ingest(event)
        for key, b in books.items():
            report = analyse(b)
            b.update(metrics=report["metrics"], changes=report["changes"])
            existing = self.db.execute(
                "SELECT 1 FROM queue WHERE version=? AND firm=?", (self.v, key)
            ).fetchone()
            if existing:
                continue
            actions = report["actions"]
            advise(actions, b["firm"], model() != "replay")
            for a in actions:
                self.db.execute(
                    "INSERT INTO queue(version,firm,id,item) VALUES (?,?,?,?)",
                    (self.v, key, a["id"], json.dumps(a)),
                )
        return books

    def onboard(self, uid):
        if USERS[uid]["role"] != "controller":
            raise PermissionError
        if not self.event:
            with self.db:
                books = self.build(True)
                self.db.execute("UPDATE state SET event=1 WHERE version=?", (self.v,))
            self.books, self.event = books, True
            self.view.cache_clear()

    def save_score(self, score):
        with self.db:
            self.db.execute(
                "UPDATE state SET score=? WHERE version=?", (json.dumps(score), self.v)
            )
        self.view.cache_clear()

    def score(self):
        raw = self.db.execute(
            "SELECT score FROM state WHERE version=?", (self.v,)
        ).fetchone()[0]
        return json.loads(raw) if raw else {"passed": False, "metrics": []}

    def scope(self, uid):
        return {k: b for k, b in self.books.items() if allowed(uid, k, b["firm"])}

    @lru_cache(maxsize=16)
    def view(self, uid):
        admin = USERS[uid]["role"] == "controller"
        out = dict(
            users={k: x["display_name"] for k, x in USERS.items()},
            admin=admin,
            onboard=admin and not self.event,
            model=model(),
            score=self.score(),
            firms={},
            actions=[],
            policies=policies(),
        )
        for key, b in self.scope(uid).items():
            lines = {
                k: {p: v for p, v in x.items() if not p.startswith("_")}
                for k, x in (b["card"] | b["gl"]).items()
            }
            firm = dict(
                firm=b["firm"],
                metrics=b["metrics"],
                changes=b["changes"],
                lines=lines,
                pending=0,
            )
            out["firms"][key] = firm
            for row in self.db.execute(
                "SELECT * FROM queue WHERE version=? AND firm=?", (self.v, key)
            ):
                a = json.loads(row["item"])
                history = [
                    dict(r)
                    for r in self.db.execute(
                        "SELECT actor,at,decision,reason,proposal FROM audit WHERE version=? AND firm=? AND id=? ORDER BY rev",
                        (self.v, key, row["id"]),
                    )
                ]
                for h in history:
                    if not admin and h["actor"] != uid:
                        h["reason"] = h["proposal"] = "Private review"
                if history and history[-1]["decision"] == "Edit":
                    a["proposal"] = history[-1]["proposal"]
                a.update(key=key, status=row["status"], rev=row["rev"], history=history)
                firm["pending"] += row["status"] == "Pending"
                out["actions"].append(a)
        out["actions"].sort(key=lambda a: (a["priority"], -abs(a["amount"])))
        return out

    def decide(self, uid, key, id, rev, decision, reason, proposal=""):
        if key not in self.scope(uid):
            raise PermissionError
        if (
            decision not in ("Approve", "Reject", "Edit")
            or not 0 < len(reason.strip()) <= 500
        ):
            raise ValueError
        where = (self.v, key, id)
        row = self.db.execute(
            "SELECT * FROM queue WHERE version=? AND firm=? AND id=?", where
        ).fetchone()
        if not row or row["status"] != "Pending" or row["rev"] != rev:
            raise ValueError
        item = json.loads(row["item"])
        admin = USERS[uid]["role"] == "controller"
        if item["tag"] == "cutoff" and not admin:
            raise PermissionError
        last = self.db.execute(
            "SELECT actor,proposal FROM audit WHERE version=? AND firm=? AND id=? ORDER BY rev DESC LIMIT 1",
            where,
        ).fetchone()
        if last and last["actor"] != uid and not admin:
            raise PermissionError
        if decision == "Approve" and not self.score()["passed"]:
            raise PermissionError
        if decision == "Edit":
            if not 0 < len(proposal.strip()) <= 2000:
                raise ValueError
        else:
            proposal = last["proposal"] if last else item["proposal"]
        status = {"Approve": "Approved", "Reject": "Rejected", "Edit": "Pending"}[
            decision
        ]
        with self.db:
            changed = self.db.execute(
                'UPDATE queue SET status=?,rev=rev+1 WHERE version=? AND firm=? AND id=? AND rev=? AND status="Pending"',
                (status, *where, rev),
            )
            if not changed.rowcount:
                raise ValueError
            self.db.execute(
                "INSERT INTO audit VALUES (?,?,?,?,?,?,?,?,?)",
                (*where, uid, stamp(), decision, reason.strip(), proposal, rev + 1),
            )
        self.view.cache_clear()
