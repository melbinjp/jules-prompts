"""The service-owned store: one SQLite database plus the service signing key.

Only the lair service identity writes here. In production the folder (the platform's home, platform.py) is owned
by the service account and is read-only (or invisible) to the agents' user; agents reach it only through
the service (lair serve). Every record is a DSSE envelope signed with the service key, so a copy of the
chain can be checked anywhere, and the newest head hashes are anchored off the box (lair anchor).

Writers take an immediate transaction (BEGIN IMMEDIATE), so two agents claiming at once cannot both win.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from . import dsse

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (root_key TEXT, task TEXT, seq INTEGER, stage TEXT, hash TEXT,
    envelope TEXT, PRIMARY KEY (root_key, task, seq));
CREATE TABLE IF NOT EXISTS projects (name TEXT PRIMARY KEY, path TEXT UNIQUE, root_key TEXT UNIQUE,
    tier TEXT, class TEXT, active TEXT);
CREATE TABLE IF NOT EXISTS items (task TEXT PRIMARY KEY, project TEXT, issue TEXT, title TEXT,
    request TEXT, priority INTEGER, state TEXT, agent TEXT, lease_hash TEXT, lease_until REAL,
    expired INTEGER DEFAULT 0, doers TEXT DEFAULT '[]', note TEXT);
CREATE TABLE IF NOT EXISTS approvals (root_key TEXT, task TEXT, kind TEXT, subject TEXT, signer TEXT,
    at TEXT, signature TEXT, extra TEXT, PRIMARY KEY (root_key, task, kind, subject, signer));
CREATE TABLE IF NOT EXISTS submissions (root_key TEXT, task TEXT, criterion TEXT, body TEXT,
    PRIMARY KEY (root_key, task, criterion));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Store:
    def __init__(self, home: Path):
        self.home = Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.db_path = self.home / "state.db"
        db = sqlite3.connect(self.db_path, timeout=30)
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()
        try:
            os.chmod(self.db_path, 0o600)  # the service account only, on every platform that honours modes
        except OSError:
            pass

    @contextmanager
    def tx(self, write: bool = True):
        db = sqlite3.connect(self.db_path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    # ---- the service key -------------------------------------------------------------------
    def _key_path(self) -> Path:
        return self.home / "service.key"

    def private_key(self) -> str:
        p = self._key_path()
        if not p.exists():
            from .evidence import new_keypair
            priv, _ = new_keypair()
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(priv)
        return p.read_text().strip()

    def public_key(self) -> str:
        return dsse.public_of(self.private_key())

    # ---- records ---------------------------------------------------------------------------
    def envelopes(self, root_key: str, task: str) -> list[dict]:
        with self.tx(write=False) as db:
            rows = db.execute("SELECT envelope FROM records WHERE root_key=? AND task=? ORDER BY seq",
                              (root_key, task)).fetchall()
        return [json.loads(r["envelope"]) for r in rows]

    def append(self, root_key: str, task: str, seq: int, stage: str, digest: str, env: dict) -> None:
        with self.tx() as db:
            n = db.execute("SELECT COUNT(*) FROM records WHERE root_key=? AND task=?", (root_key, task)).fetchone()[0]
            if n != seq:
                raise RuntimeError("concurrent transition on the same task; retry")
            db.execute("INSERT INTO records VALUES (?,?,?,?,?,?)",
                       (root_key, task, seq, stage, digest, json.dumps(env)))

    def heads(self) -> dict[str, str]:
        with self.tx(write=False) as db:
            rows = db.execute("SELECT root_key, task, hash FROM records r WHERE seq = "
                              "(SELECT MAX(seq) FROM records WHERE root_key=r.root_key AND task=r.task)").fetchall()
        return {f"{r['root_key']}/{r['task']}": r["hash"] for r in rows}

    def tasks(self, root_key: str | None = None) -> list[tuple[str, str]]:
        q = "SELECT DISTINCT root_key, task FROM records" + (" WHERE root_key=?" if root_key else "")
        with self.tx(write=False) as db:
            return [(r[0], r[1]) for r in db.execute(q, (root_key,) if root_key else ())]

    # ---- approvals and submissions ---------------------------------------------------------
    def put_approval(self, root_key, task, kind, subject, signer, at, signature, extra=None):
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO approvals VALUES (?,?,?,?,?,?,?,?)",
                       (root_key, task, kind, subject, signer, at, signature, json.dumps(extra or {})))

    def approvals(self, root_key, task, kind, subject) -> list[dict]:
        with self.tx(write=False) as db:
            rows = db.execute("SELECT signer, at, signature, extra FROM approvals WHERE root_key=? AND task=? "
                              "AND kind=? AND subject=? ORDER BY signer", (root_key, task, kind, subject)).fetchall()
        return [{"signer": r[0], "at": r[1], "signature": r[2], **json.loads(r[3])} for r in rows]

    def put_submission(self, root_key, task, criterion, body: dict):
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO submissions VALUES (?,?,?,?)",
                       (root_key, task, criterion, json.dumps(body)))

    def submissions(self, root_key, task) -> dict[str, dict]:
        with self.tx(write=False) as db:
            rows = db.execute("SELECT criterion, body FROM submissions WHERE root_key=? AND task=?",
                              (root_key, task)).fetchall()
        return {r[0]: json.loads(r[1]) for r in rows}

    # ---- projects --------------------------------------------------------------------------
    def project_by_key(self, root_key: str) -> dict | None:
        with self.tx(write=False) as db:
            r = db.execute("SELECT * FROM projects WHERE root_key=?", (root_key,)).fetchone()
        return dict(r) if r else None

    def project_by_name(self, name: str) -> dict | None:
        with self.tx(write=False) as db:
            r = db.execute("SELECT * FROM projects WHERE name=?", (name,)).fetchone()
        return dict(r) if r else None

    def set_active(self, root_key: str, task: str | None) -> None:
        with self.tx() as db:
            db.execute("UPDATE projects SET active=? WHERE root_key=?", (task, root_key))

    def meta(self, key: str, value: str | None = None) -> str | None:
        with self.tx(write=value is not None) as db:
            if value is not None:
                db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, value))
                return value
            r = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else None
