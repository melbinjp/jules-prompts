"""Software adapter's CI check: trust nothing in the pack; re-derive it.

1. lair verify-pack: service signatures, chain, spec approval, sign-offs and attestations (pack.py),
   against the roster from the pinned quality-gates commit, never the PR's own copy.
2. The committed spec is the spec the task was verified against.
3. Nothing but the exported chain changed after the verified head.
4. Protected paths come from the base branch's .lair/config.json, not the PR's.
5. The verify command and every command criterion pass when re-run here.
6. Every command criterion fails on the merge base (with the spec's test files copied there).
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from . import evidence as ev
from .core import last
from .core_util import DEFAULT_PROTECTED, GateError, git, matches_any, run, sha256
from .pack import verify_pack


def check_pack(repo: Path, task: str, base_ref: str, roster_path: Path) -> list[str]:
    chain_rel = f".lair/tasks/{task}/chain.json"
    chain_path = repo / chain_rel
    if not chain_path.exists():
        return [f"no signed chain at {chain_rel}"]
    problems, recs = verify_pack(json.loads(chain_path.read_text(encoding="utf-8")), ev.Roster.load(roster_path))
    if problems:
        return problems
    spec = recs[1]["data"]["spec"]
    spec_file = repo / ".lair" / "tasks" / task / "spec.json"
    if not spec_file.exists() or sha256(spec_file.read_text(encoding="utf-8")) != recs[1]["data"]["spec_sha256"]:
        problems.append("committed spec.json differs from the spec the task was verified against")
    sw = last(recs, "verify")["data"]["pack"]["adapter"].get("software")
    if not sw:
        return problems + ["pack has no software adapter data"]
    diff = [p for p in git(repo, "diff", "--name-only", sw["head"], "HEAD").splitlines() if p and p != chain_rel]
    if diff:
        problems.append(f"files changed after verify: {', '.join(diff)}")
    base = git(repo, "merge-base", base_ref, "HEAD")
    try:
        base_cfg = json.loads(git(repo, "show", f"{base}:.lair/config.json"))
    except (GateError, ValueError):
        return problems + ["the base branch has no .lair/config.json"]
    changed = git(repo, "diff", "--name-only", f"{base}...HEAD").splitlines()
    bad = [p for p in changed if matches_any(p, base_cfg.get("protected", DEFAULT_PROTECTED))]
    if bad:
        problems.append(f"protected files changed: {', '.join(bad)}")
    cmds = [c for c in spec["acceptance"] if c["evidence"] == "command"]
    if cmds and not spec.get("tests"):
        problems.append("software command criteria need spec.tests (the test files the base check copies)")
    for cmd, cid in [(base_cfg["verify"], "verify")] + [(c["command"], c["id"]) for c in cmds]:
        r = run(cmd, repo)
        if r["exit"] != 0:
            problems.append(f"{cid} fails when re-run in CI (exit {r['exit']})")
    with tempfile.TemporaryDirectory() as tmp:
        wt = Path(tmp) / "base"
        git(repo, "worktree", "add", "--detach", str(wt), base)
        try:
            for t in spec.get("tests", []):
                src = repo / t
                if src.exists():
                    (wt / t).parent.mkdir(parents=True, exist_ok=True)
                    (wt / t).write_bytes(src.read_bytes())
            for c in cmds:
                if run(c["command"], wt)["exit"] == 0:
                    problems.append(f"{c['id']} passes on the base too: it does not test this change")
        finally:
            git(repo, "worktree", "remove", "--force", str(wt), check=False)
    return problems


def main(argv: list[str]) -> int:
    repo = Path(git(Path("."), "rev-parse", "--show-toplevel"))
    task, base, roster = argv[0], argv[1], Path(argv[2])
    try:
        problems = check_pack(repo, task, base, roster)
    except (GateError, KeyError, ValueError) as e:
        problems = [f"evidence unreadable: {e}"]
    for p in problems:
        print(f"::error::{p}")
    print(f"evidence check: {len(problems)} problem(s)")
    return 1 if problems else 0
