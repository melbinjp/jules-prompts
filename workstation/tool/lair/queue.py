"""Lair-level work queue across projects, in the service's SQLite store.

The owner registers projects and adds items; both requests carry the owner's signature (role 'owner' in
the roster), so an agent cannot lower a project's tier or invent work. Claiming issues a lease token;
the token's holder is the doer for that one task, and every doer step checks the lease is current
(lair heartbeat renews it). One task at a time per project; at most `max_parallel` overall. An item is
done only when its chain reaches 'done'. The agent's own claim of completion is never read.
"""
from __future__ import annotations

import json
import secrets
import time
from pathlib import Path

from . import evidence as ev
from .core_util import GateError, canonical, sha256
from .store import Store

LEASE_SECONDS = 4 * 3600
MAX_PARALLEL = 4


def owner_payload(op: str, **fields) -> dict:
    return {"op": op, **fields}


class Queue:
    def __init__(self, home: Path, roster_path: Path, store: Store | None = None):
        self.home, self.roster_path = Path(home), Path(roster_path)
        self.store = store or Store(self.home)

    def roster(self) -> ev.Roster:
        return ev.Roster.load(self.roster_path)

    def _owner(self, payload: dict, approval: dict | None) -> None:
        if not approval:
            raise GateError("queue changes need the owner's signature (lair queue ... --key <owner key>)")
        r = self.roster()
        if "owner" not in r.verifiers.get(approval.get("signer", ""), {}).get("roles", []):
            raise GateError(f"{approval.get('signer')} does not hold the 'owner' role")
        try:
            r.check_signature(approval["signer"], dict(payload, signer=approval["signer"]), approval["signature"])
        except ev.EvidenceError as e:
            raise GateError(str(e))

    def register(self, name: str, path: str, tier: str, cls: str, approval: dict | None) -> None:
        from .core import Workstation, SIGNOFFS
        if tier not in SIGNOFFS or cls not in ("software", "physical", "service", "hybrid"):
            raise GateError("tier basic|standard|full; class software|physical|service|hybrid")
        self._owner(owner_payload("register", name=name, path=path, tier=tier, cls=cls), approval)
        from .core import project_key
        key = project_key(name, path)
        with self.store.tx() as db:
            db.execute("INSERT INTO projects (name, path, root_key, tier, class) VALUES (?,?,?,?,?) "
                       "ON CONFLICT(name) DO UPDATE SET path=excluded.path, root_key=excluded.root_key, "
                       "tier=excluded.tier, class=excluded.class", (name, path, key, tier, cls))

    def add(self, project: str, issue: str, title: str, request: str, approval: dict | None,
            priority: int = 50, task: str | None = None) -> dict:
        fields = dict(project=project, issue=issue, title=title, request=request, priority=priority)
        if task:
            fields["task"] = task
        self._owner(owner_payload("add", **fields), approval)
        if len(request.strip()) < 20:
            raise GateError("request text too short: the owner's request, verbatim")
        task = task or f"{project}-{issue}".replace("#", "")
        from .core import TASK_ID
        if not TASK_ID.match(task):
            raise GateError("task id: letters, digits, . _ - only, up to 64 characters")
        with self.store.tx() as db:
            if not db.execute("SELECT 1 FROM projects WHERE name=?", (project,)).fetchone():
                raise GateError(f"project {project} is not registered")
            if db.execute("SELECT 1 FROM items WHERE task=?", (task,)).fetchone():
                raise GateError(f"{task} already queued")
            db.execute("INSERT INTO items (task, project, issue, title, request, priority, state) "
                       "VALUES (?,?,?,?,?,?,'ready')", (task, project, issue, title, request, priority))
        return self.item(task)

    def item(self, task: str) -> dict:
        with self.store.tx(write=False) as db:
            r = db.execute("SELECT * FROM items WHERE task=?", (task,)).fetchone()
        if not r:
            raise GateError(f"{task} is not a queue item; the owner adds work with lair queue add")
        d = dict(r)
        d["doers"] = json.loads(d["doers"] or "[]")
        return d

    def _expire(self, db, now: float) -> None:
        for r in db.execute("SELECT task, expired FROM items WHERE state='claimed' AND lease_until < ?", (now,)).fetchall():
            n = r["expired"] + 1
            db.execute("UPDATE items SET state=?, agent=NULL, lease_hash=NULL, lease_until=0, expired=? WHERE task=?",
                       ("needs-owner" if n >= 3 else "ready", n, r["task"]))  # three expiries: a human looks

    def claim(self, agent: str, now: float | None = None) -> dict | None:
        """Lease the next ready item to a roster agent. Returns the item with its one-time lease token."""
        r = self.roster()
        if agent not in r.agents:
            raise GateError(f"{agent} is not an agent in the owner's roster")
        if agent in r.verifiers:
            raise GateError(f"{agent} is a verifier; a verifier cannot also be a doer")
        now = now or time.time()
        token = secrets.token_urlsafe(32)
        with self.store.tx() as db:
            self._expire(db, now)
            running = db.execute("SELECT project FROM items WHERE state='claimed'").fetchall()
            if len(running) >= MAX_PARALLEL:
                return None
            busy = {x[0] for x in running}
            for it in db.execute("SELECT * FROM items WHERE state='ready' ORDER BY priority DESC, task").fetchall():
                if it["project"] in busy:
                    continue
                ds = sorted(set(json.loads(it["doers"] or "[]")) | {agent})
                db.execute("UPDATE items SET state='claimed', agent=?, lease_hash=?, lease_until=?, doers=? WHERE task=?",
                           (agent, sha256(token), now + LEASE_SECONDS, json.dumps(ds), it["task"]))
                path = db.execute("SELECT path FROM projects WHERE name=?", (it["project"],)).fetchone()[0]
                out = dict(it, state="claimed", agent=agent, path=path, lease=token)
                out["prompt"] = dispatch_prompt(out)
                return out
        return None

    def check_lease(self, token: str, task: str, project: str, now: float | None = None) -> str:
        now = now or time.time()
        with self.store.tx(write=False) as db:
            r = db.execute("SELECT * FROM items WHERE lease_hash=?", (sha256(token),)).fetchone()
        if not r or r["task"] != task or r["project"] != project:
            raise GateError(f"this lease does not cover task {task}; claim it from the queue")
        if r["state"] != "claimed" or r["lease_until"] < now:
            raise GateError("the lease has expired; the item went back to the queue (lair heartbeat keeps it)")
        return r["agent"]

    def heartbeat(self, token: str, now: float | None = None) -> float:
        now = now or time.time()
        with self.store.tx() as db:
            r = db.execute("SELECT task, lease_until, state FROM items WHERE lease_hash=?", (sha256(token),)).fetchone()
            if not r or r["state"] != "claimed" or r["lease_until"] < now:
                raise GateError("no current lease for this token")
            db.execute("UPDATE items SET lease_until=? WHERE task=?", (now + LEASE_SECONDS, r["task"]))
        return now + LEASE_SECONDS

    def set_state(self, task: str, state: str, note: str | None = None) -> None:
        with self.store.tx() as db:
            db.execute("UPDATE items SET state=?, note=COALESCE(?, note), lease_hash=CASE WHEN ? IN "
                       "('done','aborted','needs-owner') THEN NULL ELSE lease_hash END WHERE task=?",
                       (state, note, state, task))

    def projects(self) -> list[dict]:
        with self.store.tx(write=False) as db:
            return [dict(r) for r in db.execute("SELECT * FROM projects ORDER BY name")]

    def report(self, now: float | None = None) -> dict:
        from .core import Workstation
        with self.store.tx() as db:
            self._expire(db, now or time.time())
            items = [dict(r) for r in db.execute("SELECT * FROM items ORDER BY project, task")]
            projects = {r["name"]: dict(r) for r in db.execute("SELECT * FROM projects")}
        rows, per = [], {}
        for it in items:
            ws = Workstation.for_project(projects[it["project"]], self.home, self.roster_path, self.store)
            try:
                recs = ws.verify_chain(it["task"])
                stage = recs[-1]["stage"] if recs else None
                reworks = sum(r["stage"] == "rework" for r in recs)
                waiting = recs[-1]["at"] if stage == "verify" else None
            except GateError as e:
                stage, reworks, waiting = f"broken: {e}", 0, None
            state = it["state"]
            if state == "claimed" and stage == "verify":
                state = "awaiting-signoff"
            rows.append({"task": it["task"], "project": it["project"], "state": state, "agent": it["agent"],
                         "stage": stage, "reworks": reworks, "awaiting_since": waiting, "note": it["note"]})
            d = per.setdefault(it["project"], {"class": projects[it["project"]]["class"],
                                               "location": _kind(projects[it["project"]]["path"]),
                                               "tier": projects[it["project"]]["tier"], "items": 0, "reworks": 0})
            d["items"] += 1
            d["reworks"] += reworks
            d[state] = d.get(state, 0) + 1
            if str(stage).startswith("broken"):
                d["broken"] = d.get("broken", 0) + 1
        for d in per.values():
            d["rework_rate"] = round(d["reworks"] / d["items"], 2) if d["items"] else 0
        return {"items": rows, "projects": per}


def dispatch_prompt(it: dict) -> str:
    return (f"Work item {it['task']} in project {it['project']}: {it['title']}.\n"
            f"Owner request (verbatim): {it['request']}\n"
            f"Set LAIR_LEASE to your lease token (it is your identity for this task; do not share it). "
            f"Run, in order: lair start {it['task']}; write .lair/tasks/{it['task']}/spec.json; lair spec; "
            "wait for spec approval if the tier needs it; lair prepare; do the work and lair submit evidence "
            "for every criterion; lair verify. Run lair heartbeat at least every 2 hours. "
            "Sign-off is by independent verifiers, never by you. If blocked, lair escalate --reason \"...\". "
            "A refused step prints why: fix the cause, never the gate.")


def render_markdown(rep: dict) -> str:
    cols = ["ready", "claimed", "awaiting-signoff", "needs-owner", "done", "aborted", "broken"]
    out = ["# Lair status", "", "| Project | class | tier | " + " | ".join(cols) + " | rework rate |",
           "|" + "---|" * (len(cols) + 4)]
    for p, d in sorted(rep["projects"].items()):
        out.append(f"| {p} | {d['class']} | {d['tier']} | " + " | ".join(str(d.get(c, 0)) for c in cols)
                   + f" | {d['rework_rate']} |")
    out += ["", "## Sign-off backlog (oldest first)", "", "| Task | waiting since (UTC) |", "|---|---|"]
    for r in sorted((r for r in rep["items"] if r["awaiting_since"]), key=lambda r: r["awaiting_since"]):
        out.append(f"| {r['task']} | {r['awaiting_since']} |")
    out += ["", "| Task | State | Stage | Agent | Reworks |", "|---|---|---|---|---|"]
    for r in rep["items"]:
        out.append(f"| {r['task']} | {r['state']} | {r['stage'] or '-'} | {r['agent'] or '-'} | {r['reworks']} |")
    return "\n".join(out) + "\n"


def _kind(location: str) -> str:
    return "service-held" if location.startswith("service:") else "git" if location.startswith("git+") else "folder"
