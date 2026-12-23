"""lair CLI. Exit 0 on success; exit 1 with the reason on a refused step.

Every state-changing command goes to the lair service (lair serve, its own account). With LAIR_DEV=1
the same operations run in-process against a dev store; a dev store's records are signed by a dev key,
which the service and CI do not accept.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path

from . import evidence as ev
from . import paths
from .core_util import GateError
from .queue import owner_payload, render_markdown


def _call(op: str, **args) -> dict:
    if paths.dev():
        from .api import execute
        return execute(op, args, paths.home(), paths.roster())
    from .service import call
    return call(paths.address(), op, **args)


def _client_project() -> str | None:
    try:
        from . import config
        return config.client().get("project")
    except GateError:
        return None


def _location(name: str, path: str) -> str:
    """'-' or 'service:': the service holds the project (no folder, no repository); a git URL
    (git+https://..., git+file://...): the service clones it; anything else: a local folder."""
    if path in ("-", "service:"):
        return f"service:{name}"
    if path.startswith(("git+", "service:")):
        return path
    return str(Path(path).resolve())


def _save_chain(root: str, args: dict, res: dict) -> None:
    """Keep a copy of the signed chain where the client is, for CI and handover. Best effort."""
    try:
        task = res.get("task") or args.get("task")
        chain = _call("export", **dict(args, task=task))["chain"]
        out = Path(root) / ".lair" / "tasks" / task / "chain.json"
        if out.parent.exists():
            out.write_text(json.dumps(chain, indent=1), encoding="utf-8")
    except (GateError, KeyError, TypeError, OSError):
        pass


def _owner_approval(a, payload: dict) -> dict:
    payload = dict(payload, signer=a.signer)
    return {"signer": a.signer, "signature": ev.sign(Path(a.key).read_text().strip(), payload)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lair")
    p.add_argument("--project", default=None, help="registered project name (else LAIR_PROJECT, the client "
                   "config, or the current folder when it is the registered project)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("start").add_argument("task")
    for name in ("spec", "prepare", "verify", "signoff", "done", "status", "resume", "export"):
        sub.add_parser(name).add_argument("task", nargs="?")
    for name in ("rework", "abort", "escalate"):
        x = sub.add_parser(name); x.add_argument("--task"); x.add_argument("--reason", required=True)
    sb = sub.add_parser("submit", help="record evidence for one criterion")
    sb.add_argument("criterion"); sb.add_argument("--task")
    sb.add_argument("--json", required=True, help="submission fields as JSON (value, unit, instrument, read_at, metadata, ref, attestation)")
    sb.add_argument("--file", help="photo, scan, document or export to store by hash")
    for name in ("approve", "reject"):
        x = sub.add_parser(name, help="verifier: store a signed spec approval or sign-off / a signed rejection")
        x.add_argument("--task"); x.add_argument("--signer", required=True)
        x.add_argument("--at", required=True); x.add_argument("--signature", required=True)
        if name == "approve":
            x.add_argument("--kind", choices=["spec", "signoff"], required=True)
        else:
            x.add_argument("--reason", required=True)
    pl = sub.add_parser("payload", help="print what a verifier signs"); pl.add_argument("--task")
    pl.add_argument("--kind", choices=["spec", "signoff", "reject"], required=True); pl.add_argument("--reason", default="")
    sg = sub.add_parser("sign", help="verifier: sign a payload with your private key file")
    sg.add_argument("--key", required=True); sg.add_argument("--signer", required=True)
    sg.add_argument("--payload", required=True, help="JSON payload; signer and at are filled in")
    sub.add_parser("keygen")
    sub.add_parser("heartbeat")
    sub.add_parser("service-key", help="the service's public key, for the owner's roster")
    h = sub.add_parser("hook"); h.add_argument("kind", choices=["claude", "codex", "cursor", "git"])
    h.add_argument("event", choices=["pretool", "stop", "context", "pre-commit", "pre-push"])
    c = sub.add_parser("ci-verify"); c.add_argument("task"); c.add_argument("base")
    c.add_argument("--roster", required=True, help="roster from the pinned quality-gates commit")
    vp = sub.add_parser("verify-pack", help="check an exported chain.json with the owner's roster, anywhere")
    vp.add_argument("chain"); vp.add_argument("--roster", required=True)
    vp.add_argument("--owner-key", action="append", help="also require the roster's owner signature (roster.json.dsse)")
    qp = sub.add_parser("queue"); qs = qp.add_subparsers(dest="qcmd", required=True)
    r = qs.add_parser("register"); r.add_argument("name"); r.add_argument("path")
    r.add_argument("--tier", required=True); r.add_argument("--class", dest="cls", required=True)
    ad = qs.add_parser("add"); ad.add_argument("project"); ad.add_argument("issue"); ad.add_argument("--title", required=True)
    ad.add_argument("--request", required=True); ad.add_argument("--priority", type=int, default=50)
    for x in (r, ad):
        x.add_argument("--signer", required=True, help="owner id"); x.add_argument("--key", required=True, help="owner key file")
    cl = qs.add_parser("claim"); cl.add_argument("--agent", required=True)
    rp = sub.add_parser("report"); rp.add_argument("--json", action="store_true")
    sub.add_parser("watchdog").add_argument("--remote", action="append", help="anchor sink to check (repeatable)")
    sub.add_parser("anchor").add_argument("--remote", action="append",
                                          help="anchor sink: file:<path>, git+<url> or - (repeatable; default: the service config)")
    ro = sub.add_parser("roster", help="owner: sign the roster; service: sync the signed roster")
    rs = ro.add_subparsers(dest="rcmd", required=True)
    x = rs.add_parser("sign"); x.add_argument("file"); x.add_argument("--key", required=True); x.add_argument("--signer", required=True)
    x = rs.add_parser("verify"); x.add_argument("file"); x.add_argument("--owner-key", action="append", required=True)
    x = rs.add_parser("sync"); x.add_argument("--config", default=None)
    tk = sub.add_parser("token", help="service host only: issue, list or revoke client tokens")
    ts = tk.add_subparsers(dest="tcmd", required=True)
    x = ts.add_parser("issue"); x.add_argument("--name", required=True)
    x.add_argument("--role", required=True, choices=["agent", "verifier", "owner", "ops"])
    x.add_argument("--days", type=int, default=30); x.add_argument("--config", default=None)
    x = ts.add_parser("revoke"); x.add_argument("--name", required=True); x.add_argument("--config", default=None)
    x = ts.add_parser("list"); x.add_argument("--config", default=None)
    sv = sub.add_parser("serve", help="run the service (as the lair service account only)")
    sv.add_argument("--config", default=None, help="the service config (default: the platform's system path)")
    sv.add_argument("--address", default=None); sv.add_argument("--home", default=None); sv.add_argument("--roster", default=None)
    a = p.parse_args(argv)
    lease = os.environ.get("LAIR_LEASE")
    root = str(Path.cwd())
    project = a.project or os.environ.get("LAIR_PROJECT") or (None if paths.dev() else _client_project())

    try:
        if a.cmd == "hook":
            from . import hooks
            if a.kind == "git":
                return hooks.git_pre_commit() if a.event == "pre-commit" else hooks.git_pre_push()
            return hooks.agent_hook(a.kind, a.event)
        if a.cmd == "ci-verify":
            from . import ci
            return ci.main([a.task, a.base, a.roster])
        if a.cmd == "verify-pack":
            from . import pack
            if a.owner_key:
                from . import roster as ro
                data = Path(a.roster).read_bytes()
                print(f"roster signed by {ro.verify(data, json.loads(Path(a.roster + '.dsse').read_text()), a.owner_key)}")
            return pack.main(a.chain, a.roster)
        if a.cmd == "serve":
            from . import config
            from .service import serve
            cfg = config.service(a.config) if (a.config or not (a.address and a.home)) else {"anchor": {"sinks": []}}
            home = Path(a.home or paths.home(cfg))
            if cfg.get("roster", {}).get("source"):
                from . import roster as ro
                from .store import Store
                print(json.dumps(ro.sync(cfg, home, Store(home))), file=sys.stderr)
            serve(a.address or cfg["listen"], home, Path(a.roster or paths.roster(cfg) if not a.home else
                                                       a.roster or home / "roster.json"), cfg=cfg)
            return 0
        if a.cmd == "roster":
            from . import roster as ro
            if a.rcmd == "sign":
                print(ro.sign(Path(a.file), Path(a.key).read_text().strip(), a.signer)); return 0
            if a.rcmd == "verify":
                data = Path(a.file).read_bytes()
                env = json.loads(Path(a.file + ".dsse").read_text(encoding="utf-8"))
                print(f"signed by {ro.verify(data, env, a.owner_key)}"); return 0
            from . import config
            from .store import Store
            cfg = config.service(a.config)
            print(json.dumps(ro.sync(cfg, paths.home(cfg), Store(paths.home(cfg))))); return 0
        if a.cmd == "token":
            from . import config, tokens
            from .store import Store
            st = Store(paths.home(config.service(a.config)))
            if a.tcmd == "issue":
                print(json.dumps(tokens.issue(st, a.name, a.role, a.days)))
            elif a.tcmd == "revoke":
                print(json.dumps({"revoked": tokens.revoke(st, a.name)}))
            else:
                print(json.dumps(tokens.listing(st), indent=1))
            return 0
        if a.cmd == "keygen":
            priv, pub = ev.new_keypair()
            print(json.dumps({"private_key": priv, "public_key": pub,
                              "note": "keep private_key with the verifier only; give public_key to the owner's roster"}))
            return 0
        if a.cmd == "sign":
            payload = dict(json.loads(a.payload), signer=a.signer)
            if payload.get("at") in (None, "<at>"):
                payload["at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            print(json.dumps({"signer": a.signer, "at": payload["at"], "statement": payload.get("statement"),
                              "signature": ev.sign(Path(a.key).read_text().strip(), payload)}))
            return 0
        if a.cmd == "queue":
            if a.qcmd == "register":
                loc = _location(a.name, a.path)
                res = _call("queue_register", name=a.name, path=loc, tier=a.tier, cls=a.cls,
                            approval=_owner_approval(a, owner_payload("register", name=a.name, path=loc,
                                                                     tier=a.tier, cls=a.cls)))
            elif a.qcmd == "add":
                res = _call("queue_add", project=a.project, issue=a.issue, title=a.title, request=a.request,
                            priority=a.priority, approval=_owner_approval(a, owner_payload(
                                "add", project=a.project, issue=a.issue, title=a.title, request=a.request,
                                priority=a.priority)))
            else:
                res = _call("claim", agent=a.agent)
                if not res["item"]:
                    print("nothing to claim")
                    return 3
            print(json.dumps(res, indent=2))
            return 0
        if a.cmd == "report":
            rep = _call("report")
            print(json.dumps(rep, indent=2) if a.json else render_markdown(rep))
            return 0
        if a.cmd == "watchdog":
            f = _call("watchdog", remote=a.remote)["findings"]
            print("\n".join(f"- {x}" for x in f) or "- no findings")
            return 1 if f else 0
        if a.cmd == "anchor":
            print(json.dumps(_call("anchor", remote=a.remote)))
            return 0
        if a.cmd == "service-key":
            print(json.dumps(_call("service_key")))
            return 0
        if a.cmd == "heartbeat":
            print(json.dumps(_call("heartbeat", lease=lease)))
            return 0
        args = {"lease": lease, "task": getattr(a, "task", None)}
        args.update({"project": project} if project else {"root": root})
        if a.cmd == "start":
            res = _call("intake", **args)
        elif a.cmd == "submit":
            extra = {}
            if a.file:
                fp = Path(a.file)
                if not fp.exists() or fp.stat().st_size == 0:
                    raise GateError(f"{fp} is missing or empty")
                extra = {"file_b64": base64.b64encode(fp.read_bytes()).decode(), "filename": fp.name}
            res = _call("submit", criterion=a.criterion, fields=json.loads(a.json), **extra, **args)
        elif a.cmd in ("rework", "abort", "escalate"):
            res = _call(a.cmd, reason=a.reason, **args)
        elif a.cmd == "approve":
            res = _call("approve", kind=a.kind, signer=a.signer, at=a.at, signature=a.signature, **args)
        elif a.cmd == "reject":
            res = _call("reject", signer=a.signer, at=a.at, reason=a.reason, signature=a.signature, **args)
        elif a.cmd == "payload":
            res = _call("payload", kind=a.kind, reason=a.reason, **args)
        elif a.cmd == "spec":
            task = args["task"] or _call("status", **args)["active"]
            local = Path(root) / ".lair" / "tasks" / str(task) / "spec.json"
            if local.exists():
                args.update(task=task, spec=json.loads(local.read_text(encoding="utf-8")))
            res = _call("spec", **args)
        else:
            res = _call(a.cmd, **args)
        if a.cmd in ("verify", "signoff", "done", "export"):
            _save_chain(root, args, res)
        if a.cmd == "resume":
            print(res["brief"])
        else:
            print(json.dumps(res, indent=2))
        return 0
    except (GateError, ev.EvidenceError) as e:
        print(f"lair: refused: {e}", file=sys.stderr)
        return 1
