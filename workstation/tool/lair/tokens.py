"""Client tokens for the remote service (HTTPS). Issued on the service host by its account
(lair token issue); only the SHA-256 of a token is stored. A token says who the caller is and which
role it acts in. It is transport authorization only: every operation still needs its own proof
(a lease for doer steps, roster signatures for approvals, the owner's signature for queue changes).
"""
from __future__ import annotations

import hmac
import secrets
import time

from .core_util import GateError, sha256

ANY = {"service_key", "status", "projects", "payload", "resume", "export", "report"}
ROLE_OPS = {
    "agent": ANY | {"claim", "heartbeat", "intake", "spec", "prepare", "verify", "done", "submit",
                    "rework", "abort", "escalate", "signoff"},
    "verifier": ANY | {"approve", "reject", "signoff"},
    "ops": ANY | {"anchor", "watchdog"},
}
ROLES = ("agent", "verifier", "owner", "ops")


def _init(store) -> None:
    with store.tx() as db:
        db.execute("CREATE TABLE IF NOT EXISTS tokens (name TEXT PRIMARY KEY, hash TEXT UNIQUE, role TEXT, "
                   "expires REAL, revoked INTEGER DEFAULT 0)")


def issue(store, name: str, role: str, days: int = 30) -> dict:
    if role not in ROLES:
        raise GateError(f"role must be one of {', '.join(ROLES)}")
    _init(store)
    token = "lair_" + secrets.token_urlsafe(32)
    with store.tx() as db:
        db.execute("INSERT OR REPLACE INTO tokens VALUES (?,?,?,?,0)", (name, sha256(token), role, time.time() + days * 86400))
    return {"name": name, "role": role, "token": token, "expires_in_days": days,
            "note": "give the token to that client only (its token_file); it is shown once"}


def revoke(store, name: str) -> bool:
    _init(store)
    with store.tx() as db:
        return db.execute("UPDATE tokens SET revoked=1 WHERE name=?", (name,)).rowcount > 0


def listing(store) -> list[dict]:
    _init(store)
    with store.tx(write=False) as db:
        return [{"name": r[0], "role": r[1], "expires": r[2], "revoked": bool(r[3])}
                for r in db.execute("SELECT name, role, expires, revoked FROM tokens ORDER BY name")]


def authenticate(store, token: str | None) -> dict:
    if not token:
        raise GateError("authentication required: send Authorization: Bearer <token>")
    _init(store)
    h = sha256(token)
    with store.tx(write=False) as db:
        r = db.execute("SELECT name, hash, role, expires, revoked FROM tokens WHERE hash=?", (h,)).fetchone()
    if not r or not hmac.compare_digest(r[1], h) or r[4] or r[3] < time.time():
        raise GateError("token unknown, revoked or expired")
    return {"name": r[0], "role": r[2]}


def authorize(who: dict, op: str, args: dict) -> None:
    if who["role"] == "owner":
        return
    if op not in ROLE_OPS.get(who["role"], set()):
        raise GateError(f"{who['name']} ({who['role']}) may not call {op}")
    if op == "claim" and args.get("agent") != who["name"]:
        raise GateError(f"token {who['name']} may claim only as itself, not as {args.get('agent')}")
    if op in ("approve", "reject") and args.get("signer") != who["name"]:
        raise GateError(f"token {who['name']} may submit only its own signatures")
