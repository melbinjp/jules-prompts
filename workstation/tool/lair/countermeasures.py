"""Countermeasures against agent failure tendencies on long, multi-step work.

Self-contained: pure detectors plus small state helpers. The stage machine and hooks call them at
the points named in each section. Each detector is deterministic; none asks a model.

  T1 premature done        claim_without_evidence()     Stop hook
  T2 context loss          checkpoint() / rehydrate()   every transition; SessionStart, PreCompact
  T3 step skipping         edit_before_work()           PreToolUse
  T4 weakened tests        test_weakening()             software verify
  T5 scope drift           out_of_scope()               verify (software paths; any class criteria)
  T6 looping / thrashing   record_failure()/thrashing() verify failure -> escalate
  T7 hallucinated files    unresolved_references()      software verify
  T8 giving up silently    escalate() / escalated()     Stop hook, queue
  T9 sycophantic review    not_independent()            signoff and attestations
  T10 oversized tasks      oversized_spec()/oversized_diff()  spec and verify
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
import time
from pathlib import Path

LIMITS = {"criteria": 8, "scope_paths": 15, "changed_lines": 400, "changed_files": 20,
          "same_failure": 3}

# ---- T1 premature done -------------------------------------------------------------------
DONE_CLAIM = re.compile(r"\b(?:all (?:tests|checks) (?:pass|passed|green)|(?:task|work|it|everything) is "
                        r"(?:done|complete|finished|ready)|(?:i(?:'ve| have)) (?:finished|completed|implemented"
                        r" everything)|successfully (?:completed|implemented)|ready (?:for|to) (?:merge|review|ship))", re.I)


def claim_without_evidence(message: str, stage: str | None) -> str | None:
    if stage in ("verify", "signoff", "done"):
        return None
    m = DONE_CLAIM.search(message or "")
    if m:
        return (f"you said \"{m.group(0)}\" but the task is at '{stage}'. Completion is a state: run "
                "lair verify. If you cannot finish, run lair escalate --reason \"...\".")
    return None


# ---- T2 context loss ---------------------------------------------------------------------
def rehydrate(ws, task: str) -> str:
    """A resumption brief built only from the chain and submissions, never from chat history."""
    recs = ws.verify_chain(task)
    if not recs:
        return f"Task {task}: no records."
    intake = recs[0]["data"]
    lines = [f"# Resume task {task}: {intake['title']}", "",
             f"Stage: {recs[-1]['stage']} (record {len(recs) - 1}, hash {recs[-1]['hash'][:12]})",
             f"Doer: {intake['doer']}", "", "Owner request (verbatim):", intake["request"], ""]
    if len(recs) > 1 and recs[1]["stage"] == "spec":
        spec = recs[1]["data"]["spec"]
        subs = ws.store.submissions(ws.key(), task)
        lines.append(f"Class {spec['class']}, tier {spec['tier']}. Criteria:")
        for c in spec["acceptance"]:
            have = c["id"] in subs or c["evidence"] == "command"
            lines.append(f"- {c['id']} ({c['evidence']}): {'evidence submitted' if have else 'NO EVIDENCE YET'}")
        if spec.get("scope", {}).get("paths"):
            lines.append(f"Scope: {', '.join(spec['scope']['paths'])}")
    fails = failures(ws, task)
    if fails:
        lines += ["", f"Last verify failure ({len(fails)} so far):", fails[-1]["summary"][:1500]]
    nxt = {"intake": "write the spec, then lair spec",
           "spec": "get the spec approved if the tier needs it, then lair prepare",
           "prepare": "do the work, submit evidence per criterion, lair verify",
           "rework": "fix what the rework record says, resubmit evidence, lair verify",
           "verify": "wait for independent sign-off", "signoff": "lair done", "done": "nothing",
           "abort": "nothing (aborted)"}
    rw = [r for r in recs if r["stage"] == "rework"]
    if rw:
        lines += ["", f"Rework requested ({len(rw)}x). Latest reason: {rw[-1]['data']['reason']}"]
    lines += ["", f"Next action: {nxt[recs[-1]['stage']]}",
              "Do not rely on memory of earlier turns; this brief is the state."]
    return "\n".join(lines)


def checkpoint(ws, task: str) -> Path:
    out = ws.task_dir(task) / "RESUME.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rehydrate(ws, task), encoding="utf-8")
    return out


# ---- T3 step skipping --------------------------------------------------------------------
def edit_before_work(rel_path: str, stage: str | None) -> str | None:
    if stage in (None, "prepare", "rework", "done", "abort"):
        return None
    if rel_path.replace("\\", "/").startswith(".lair/tasks/") and stage in ("intake", "spec"):
        return None  # writing the spec is the work of these stages
    if stage in ("intake", "spec"):
        return f"the task is at '{stage}': write the spec and reach 'prepare' before changing {rel_path}"
    return f"the task is at '{stage}' (verified): further edits invalidate the evidence; start a new task"


# ---- T4 weakened tests -------------------------------------------------------------------
TEST_FILE = re.compile(r"(^|/)(tests?/|test_[^/]*\.py$|[^/]*_test\.py$|[^/]*\.(?:test|spec)\.[jt]sx?$)")
ASSERT = re.compile(r"\bassert\b|\bexpect\s*\(|\.assert[A-Z]\w*\(|\bshould\.")
SKIP = re.compile(r"@pytest\.mark\.(?:skip|xfail)|pytest\.skip\(|unittest\.skip|\b(?:it|test|describe)\.(?:skip|todo)\(|\bxit\(|\bxdescribe\(")
TRIVIAL = re.compile(r"^\+\s*(?:assert\s+(?:True|1|not\s+False)\b|expect\((?:true|1)\)\.toBe\((?:true|1)\))")


def test_weakening(diff: str) -> list[str]:
    """Unified diff (git diff base...HEAD). Flags removed assertions, new skips, trivial asserts,
    deleted test files."""
    findings, cur, removed, added = [], None, {}, {}
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            cur = line.split(" b/")[-1]
            continue
        if line.startswith("deleted file mode") and cur and TEST_FILE.search(cur):
            findings.append(f"test file deleted: {cur}")
        if not cur or not TEST_FILE.search(cur) or line.startswith(("+++", "---")):
            continue
        if line.startswith("-") and ASSERT.search(line):
            removed[cur] = removed.get(cur, 0) + 1
        if line.startswith("+") and ASSERT.search(line):
            added[cur] = added.get(cur, 0) + 1
        if line.startswith("+") and SKIP.search(line):
            findings.append(f"test skipped in {cur}: {line[1:].strip()[:80]}")
        if TRIVIAL.search(line):
            findings.append(f"assertion that cannot fail in {cur}: {line[1:].strip()[:80]}")
    for f, n in removed.items():
        if n > added.get(f, 0):
            findings.append(f"{n - added.get(f, 0)} assertion(s) removed net in {f}")
    return findings


# ---- T5 scope drift ----------------------------------------------------------------------
def out_of_scope(changed: list[str], allowed: list[str], matches_any) -> list[str]:
    return [p for p in changed if not matches_any(p, allowed)]


# ---- T6 looping / thrashing --------------------------------------------------------------
def _flog(ws, task):
    return ws.task_dir(task) / "failures.jsonl"


def failures(ws, task) -> list[dict]:
    p = _flog(ws, task)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def record_failure(ws, task: str, summary: str, tree: str | None) -> dict:
    sig = re.sub(r"\d+(\.\d+)?s\b|0x[0-9a-f]+|/tmp/\S+", "", summary)  # strip timings, addresses, temp paths
    from .core_util import sha256
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "sig": sha256(sig)[:16], "tree": tree, "summary": summary}
    p = _flog(ws, task)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def thrashing(entries: list[dict], limit: int = LIMITS["same_failure"]) -> str | None:
    if len(entries) >= limit and len({e["sig"] for e in entries[-limit:]}) == 1:
        return f"the same verify failure {limit} times in a row"
    trees = [e["tree"] for e in entries if e.get("tree")]
    if len(trees) >= 3 and trees[-1] in trees[:-2] and trees[-1] != trees[-2]:
        return "the work returned to a tree that already failed (an undo/redo loop)"
    return None


# ---- T7 hallucinated files and modules ---------------------------------------------------
REL_IMPORT_JS = re.compile(r"""(?:import\s[^'"]*from\s*|require\(\s*|import\(\s*)['"](\.{1,2}/[^'"]+)['"]""")


def unresolved_references(root: Path, changed: list[str]) -> list[str]:
    out = []
    local_tops = {p.stem for p in root.glob("*.py")} | {p.name for p in root.iterdir() if (p / "__init__.py").exists()}
    for rel in changed:
        p = root / rel
        if not p.exists():
            continue
        if p.suffix == ".py":
            try:
                tree = ast.parse(p.read_text(encoding="utf-8"))
            except SyntaxError as e:
                out.append(f"{rel}: does not parse ({e.msg}, line {e.lineno})")
                continue
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module.split(".")[0]]
                for n in names:
                    if n in local_tops or n in sys.builtin_module_names or n in getattr(sys, "stdlib_module_names", ()):
                        continue
                    if importlib.util.find_spec(n) is None:
                        out.append(f"{rel}: imports '{n}', which is neither installed nor in the repository")
        elif p.suffix in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"):
            for m in REL_IMPORT_JS.finditer(p.read_text(encoding="utf-8", errors="replace")):
                target = (p.parent / m.group(1)).resolve()
                cands = [target] + [target.with_suffix(s) for s in (".js", ".ts", ".tsx", ".jsx", ".mjs")] + \
                        [target / f"index{s}" for s in (".js", ".ts")]
                if not any(c.exists() for c in cands):
                    out.append(f"{rel}: imports '{m.group(1)}', which does not exist")
    return out


# ---- T8 giving up silently ---------------------------------------------------------------
def escalate(ws, task: str, reason: str) -> Path:
    if len(reason.strip()) < 20:
        raise ValueError("say what blocks you, what you tried and what you need (20+ characters)")
    p = ws.task_dir(task) / "ESCALATED.json"
    p.write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "reason": reason,
                             "resume": rehydrate(ws, task)}), encoding="utf-8")
    try:
        ws.queue().set_state(task, "needs-owner", reason[:500])
    except Exception:
        pass  # a task without a queue item still carries ESCALATED.json
    return p


def escalated(ws, task: str) -> dict | None:
    p = ws.task_dir(task) / "ESCALATED.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


# ---- T9 sycophantic or self review -------------------------------------------------------
def not_independent(signer: str, doer: str, roster) -> str | None:
    if signer == doer:
        return "the doer cannot verify their own work"
    s_op = roster.verifiers.get(signer, {}).get("operator")
    d_op = (getattr(roster, "agents", {}).get(doer) or roster.verifiers.get(doer) or {}).get("operator")
    if s_op and s_op == d_op:
        return f"{signer} and the doer {doer} run under the same operator ({s_op}): not independent"
    return None


# ---- T10 oversized tasks -----------------------------------------------------------------
def oversized_spec(spec: dict) -> str | None:
    n = len(spec.get("acceptance", []))
    paths = len(spec.get("scope", {}).get("paths", []))
    if n > LIMITS["criteria"] or paths > LIMITS["scope_paths"]:
        return (f"task too large ({n} criteria, {paths} scope paths; limits {LIMITS['criteria']} and "
                f"{LIMITS['scope_paths']}). Split it into tasks that each deliver one observable result.")
    return None


def oversized_diff(numstat: str) -> str | None:
    lines, files = 0, 0
    for row in numstat.splitlines():
        parts = row.split("\t")
        if len(parts) == 3 and not parts[2].startswith(".lair/"):
            files += 1
            lines += sum(int(x) for x in parts[:2] if x.isdigit())
    if lines > LIMITS["changed_lines"] or files > LIMITS["changed_files"]:
        return (f"change too large ({lines} lines in {files} files; limits {LIMITS['changed_lines']} and "
                f"{LIMITS['changed_files']}). Split the task; large agent diffs are where unreviewed errors hide.")
    return None
