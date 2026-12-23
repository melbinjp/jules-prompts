"""The operations the lair service performs. The CLI calls them in-process (LAIR_DEV=1) or through the
service (lair serve); either way this one function is the whole surface, and every argument is data."""
from __future__ import annotations

import base64
import json
import tempfile
from pathlib import Path

from . import evidence as ev
from .core import Workstation, approval_payload
from .core_util import GateError

DOER_STEPS = {"intake", "spec", "prepare", "verify", "done"}


def _brief(rec: dict) -> dict:
    out = {"task": rec["task"], "stage": rec["stage"], "hash": rec["hash"]}
    if rec["stage"] == "verify":
        out["pack_sha256"] = rec["data"]["pack_sha256"]
    if rec["stage"] in ("spec",):
        out["spec_sha256"] = rec["data"]["spec_sha256"]
    if rec["stage"] == "done":
        out["adapter"] = rec["data"]["adapter"]
    return out


def execute(op: str, a: dict, home: Path, roster: Path, cfg: dict | None = None) -> dict:
    from . import countermeasures as cm
    from .queue import Queue
    q = Queue(home, roster)
    if op == "claim":
        return {"item": q.claim(a["agent"])}
    if op == "heartbeat":
        return {"lease_until": q.heartbeat(a["lease"])}
    if op == "queue_register":
        q.register(a["name"], a["path"], a["tier"], a["cls"], a.get("approval"))
        return {"registered": a["name"]}
    if op == "queue_add":
        return {"item": q.add(a["project"], a["issue"], a["title"], a["request"], a.get("approval"),
                              a.get("priority", 50))}
    if op == "service_key":
        return {"public_key": q.store.public_key()}
    if op == "report":
        return q.report()
    if op == "anchor":
        from .anchor import anchor
        return anchor(q.store, a.get("remote") or (cfg or {}).get("anchor", {}).get("sinks"))
    if op == "watchdog":
        from .watchdog import scan_local
        return {"findings": scan_local(q, anchor_remote=a.get("remote") or (cfg or {}).get("anchor", {}).get("sinks"))}
    if op == "projects":
        return {"projects": [{"name": p["name"], "class": p["class"], "tier": p["tier"], "active": p["active"],
                              "location": p["path"]} for p in q.projects()]}
    if a.get("project"):  # any machine, any project kind: name the project, the service holds the rest
        row = q.store.project_by_name(a["project"])
        if not row:
            raise GateError(f"project {a['project']} is not registered")
        ws = Workstation.for_project(row, home, roster, q.store, a.get("lease"))
    elif a.get("root"):
        ws = Workstation.open(a["root"], home, roster, a.get("lease"))
        ws.store = q.store
    else:
        raise GateError("name the project (--project, LAIR_PROJECT or the client config)")
    task = a.get("task") or ws.active()
    if op == "status":
        return {"active": task, "stage": ws.stage(task) if task else None,
                "escalated": bool(task and cm.escalated(ws, task))}
    if not task:
        raise GateError("no active task; claim one and run lair start <task>")
    if op == "spec" and isinstance(a.get("spec"), dict):  # the client uploads the spec it wrote
        ws._doer(task)
        p = ws.spec_path(task)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(a["spec"], indent=1), encoding="utf-8")
    if op in DOER_STEPS:
        return _brief(getattr(ws, op)(task))
    if op == "signoff":
        return _brief(ws.signoff(task))
    if op in ("rework", "abort"):
        return _brief(getattr(ws, op)(task, a["reason"]))
    if op == "reject":
        return _brief(ws.reject(task, a["signer"], a["at"], a["reason"], a["signature"]))
    if op == "approve":
        subject = ws.add_approval(task, a["kind"], a["signer"], a["at"], a["signature"])
        return {"stored": a["kind"], "subject": subject}
    if op == "payload":  # what a verifier signs, for lair sign
        subject, _ = ws.subject(task, a["kind"] if a["kind"] != "reject" else "signoff")
        extra = {"reason": a["reason"]} if a["kind"] == "reject" else {}
        return {"payload": approval_payload(a["kind"], task, subject, "<signer>", "<at>", **extra)}
    if op == "submit":
        recs = ws.verify_chain(task)
        crit = {c["id"]: c for c in ws.spec_of(recs)["acceptance"]}.get(a["criterion"])
        if not crit:
            raise GateError(f"no criterion {a['criterion']}")
        doer = ws._doer(task)
        f = None
        if a.get("file_b64"):
            tmp = Path(tempfile.mkdtemp()) / Path(a.get("filename") or "evidence.bin").name
            tmp.write_bytes(base64.b64decode(a["file_b64"]))
            f = tmp
        sub = ev.make_submission(crit["evidence"], a["criterion"], doer, a.get("fields", {}), ws.blobs(), f)
        return {"stored": a["criterion"], "sha256": ws.submit(task, sub)}
    if op == "resume":
        return {"brief": cm.rehydrate(ws, task)}
    if op == "escalate":
        ws._doer(task)
        try:
            return {"escalated": str(cm.escalate(ws, task, a["reason"]))}
        except ValueError as e:
            raise GateError(str(e))
    if op == "export":
        out = ws.export(task)
        return {"path": str(out) if out else None, "chain": {"task": task, "root_key": ws.key(),
                                                            "envelopes": ws.store.envelopes(ws.key(), task)}}
    raise GateError(f"unknown operation {op}")
