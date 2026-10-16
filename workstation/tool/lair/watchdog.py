"""Watchdog: for every registered repository, check that its protections are still in place.

Read-only. Takes a `fetch(path) -> dict|list` (GitHub REST GET) so it runs with `gh api` in CI and
with a stub in tests. Each finding names the repository, the check and what was found.
"""
from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
from pathlib import Path

REQUIRED_CHECKS = {"gate / verify", "gate / secrets / gitleaks", "gate / self-check / no-silent-exits",
                   "evidence / verify"}
GATE_PIN = re.compile(r"quality-gates/\.github/workflows/gate-[a-z]+\.yml@([0-9a-f]{40})")


def gh_fetch(path: str):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"GET {path}: {r.stderr.strip()}")
    return json.loads(r.stdout or "null")


def file_text(fetch, owner: str, repo: str, path: str) -> str | None:
    try:
        data = fetch(f"repos/{owner}/{repo}/contents/{path}")
    except RuntimeError:
        return None
    return base64.b64decode(data["content"]).decode("utf-8", "replace")


def check_repo(fetch, owner: str, repo: str, expected_sha: str) -> list[str]:
    f: list[str] = []
    try:
        rules = fetch(f"repos/{owner}/{repo}/rules/branches/main")
    except RuntimeError as e:
        return [f"{repo}: cannot read rules ({e})"]
    types = {r["type"] for r in rules}
    for t in ("pull_request", "required_status_checks", "non_fast_forward", "deletion"):
        if t not in types:
            f.append(f"{repo}: rule '{t}' missing on main")
    checks = set()
    for r in rules:
        if r["type"] == "required_status_checks":
            checks |= {c["context"] for c in r["parameters"]["required_status_checks"]}
        # Single approval system: the lair sign-off (checked by evidence / verify) is the approval;
        # a GitHub review count is not required, so it is not checked here.
    missing = REQUIRED_CHECKS - checks
    if missing:
        f.append(f"{repo}: required checks missing: {', '.join(sorted(missing))}")
    gates = file_text(fetch, owner, repo, ".github/workflows/gates.yml")
    if gates is None:
        f.append(f"{repo}: .github/workflows/gates.yml missing")
    else:
        pins = set(GATE_PIN.findall(gates))
        if not pins:
            f.append(f"{repo}: gate not pinned to a commit sha")
        elif pins != {expected_sha}:
            f.append(f"{repo}: gate pinned to {', '.join(sorted(p[:12] for p in pins))}, expected {expected_sha[:12]}")
        if re.search(r"continue-on-error:\s*true|\|\|\s*true", gates):
            f.append(f"{repo}: gates.yml hides failures")
    owners = file_text(fetch, owner, repo, ".github/CODEOWNERS")
    if owners is None or "/.github/" not in owners:
        f.append(f"{repo}: CODEOWNERS missing or does not cover /.github/")
    agents = file_text(fetch, owner, repo, "AGENTS.md")
    if agents is None or "quality-gates:contract:begin" not in agents:
        f.append(f"{repo}: AGENTS.md contract block missing")
    runs = fetch(f"repos/{owner}/{repo}/actions/workflows/gates.yml/runs?branch=main&per_page=1")
    latest = (runs or {}).get("workflow_runs") or []
    if not latest:
        f.append(f"{repo}: gate has never run on main")
    elif latest[0].get("conclusion") != "success":
        f.append(f"{repo}: latest gate run on main is {latest[0].get('conclusion')}")
    return f


def main(argv: list[str]) -> int:
    owner, repos_file, expected_sha = argv[0], Path(argv[1]), argv[2]
    repos = json.loads(repos_file.read_text())
    findings: list[str] = []
    for name, cfg in repos.items():
        if cfg.get("tier") == "local-only":
            continue
        findings += check_repo(gh_fetch, owner, name, expected_sha)
    print("# Watchdog report\n")
    print("\n".join(f"- {x}" for x in findings) or "- no findings")
    print(f"\n{len(findings)} finding(s) across {len(repos)} repositories")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


# ---- domain-neutral local scan ---------------------------------------------------------------
def scan_local(queue, now: float | None = None, stale_days: int = 7, anchor_remote: str | None = None) -> list[str]:
    """Every registered project, any class: chains signed and intact, nothing stalled, roster unchanged,
    and (with a remote) the store still extends the last off-box anchor."""
    import calendar
    import time as _t
    from .core import Workstation
    from .core_util import GateError, sha256
    now = now or _t.time()
    findings: list[str] = []
    with queue.store.tx(write=False) as db:
        projects = [dict(r) for r in db.execute("SELECT * FROM projects")]
    for p in projects:
        ws = Workstation.for_project(p, queue.home, queue.roster_path, queue.store)
        for key, task in queue.store.tasks(p["root_key"]):
            try:
                recs = ws.verify_chain(task)
            except GateError as e:
                findings.append(f"{p['name']}/{task}: {e}")
                continue
            if recs and recs[-1]["stage"] not in ("done", "abort"):
                age = now - calendar.timegm(_t.strptime(recs[-1]["at"], "%Y-%m-%dT%H:%M:%SZ"))
                if age > stale_days * 86400:
                    findings.append(f"{p['name']}/{task}: at '{recs[-1]['stage']}' for {int(age // 86400)} days")
    roster = queue.roster_path
    cur = sha256(roster.read_bytes()) if roster.exists() else "missing"
    seen = queue.store.meta("roster_sha256")
    if seen and seen != cur:
        findings.append(f"verifier roster changed since the last scan ({roster}); confirm the owner changed it")
    queue.store.meta("roster_sha256", cur)
    if anchor_remote:
        from .anchor import check
        findings += check(queue.store, anchor_remote, queue.store.public_key())
    return findings
