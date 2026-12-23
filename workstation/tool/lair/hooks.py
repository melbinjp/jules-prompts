"""Hook entry points for git and agent harnesses: fast feedback, not the enforcement.

These hooks are ADVISORY. They run as the agent's own user, so a determined agent can get around them.
The real controls are elsewhere: the service owns and signs state (service.py, store.py), CI re-derives
the evidence (lair ci-verify, lair verify-pack), and the server-side ruleset refuses unverified merges.
The hooks only catch the common mistakes early, so we keep a handful of patterns, not an arms race.

Formats (checked against the vendors' docs, 2026-10-16):
  claude  PreToolUse -> {"hookSpecificOutput":{"hookEventName":"PreToolUse",
                         "permissionDecision":"deny","permissionDecisionReason":...}}
          Stop       -> {"decision":"block","reason":...}
          SessionStart -> {"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":...}}
  codex   same shapes as claude
  cursor  preToolUse/beforeShellExecution -> {"permission":"deny","user_message":...,"agent_message":...}
          stop       -> {"followup_message": ...}
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import paths
from .core_util import DEFAULT_PROTECTED, git, matches_any, sha256

BYPASS = [  # five advisory patterns; anything cleverer is caught by CI and the ruleset
    (r"--no-verify\b|\bcommit\s+(?:[^|;&]*\s)?-n\b", "skipping git hooks"),
    (r"core\.hooksPath", "changing the git hooks path"),
    (r"\bpush\b[^|;&]*(?:--force\b|-f\b|--force-with-lease)", "force-pushing"),
    (r"\bpush\b[^|;&]*\b(?:main|master)\b", "pushing to the default branch"),
    (r"disableAllHooks|--dangerously-skip-permissions|bypassPermissions", "disabling agent hooks or permissions"),
]
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch", "Write File", "Edit File"}
SHELL_TOOLS = {"Bash", "PowerShell", "Shell", "shell", "exec_command", "local_shell"}


@dataclass
class View:
    """What a hook may know: the project root and the service's answer about its active task."""
    root: Path
    active: str | None = None
    stage: str | None = None
    escalated: bool = False
    home: Path | None = None

    @classmethod
    def query(cls, cwd: str) -> "View":
        from .cli import _call
        root = Path(cwd).resolve()
        try:
            root = Path(git(root, "rev-parse", "--show-toplevel"))
        except Exception:
            pass
        st = _call("status", root=str(root))
        return cls(root, st.get("active"), st.get("stage"), bool(st.get("escalated")), paths.home())

    @classmethod
    def of(cls, ws) -> "View":
        from .countermeasures import escalated
        t = ws.active()
        return cls(ws.root, t, ws.stage(t) if t else None, bool(t and escalated(ws, t)), ws.home)


def _protected(root: Path) -> list[str]:
    try:
        return json.loads((root / ".lair" / "config.json").read_text(encoding="utf-8")).get("protected", DEFAULT_PROTECTED)
    except (OSError, ValueError):
        return DEFAULT_PROTECTED


def check_shell(command: str) -> str | None:
    for pat, why in BYPASS:
        if re.search(pat, command, re.I):
            return f"blocked: {why} is not allowed in the workstation (advisory hook; CI enforces)"
    return None


def check_edit(path: str, v: View) -> str | None:
    p = Path(path).resolve()
    try:
        rel = str(p.relative_to(v.root.resolve())).replace("\\", "/")
    except ValueError:
        if v.home and str(p).startswith(str(Path(v.home).resolve())):
            return "blocked: workstation state is written only by the lair service"
        return None
    if matches_any(rel, _protected(v.root)):
        return f"blocked: {rel} is protected (gate files are owned by quality-gates)"
    if v.active:
        from .countermeasures import edit_before_work  # T3
        why = edit_before_work(rel, v.stage)
        if why:
            return f"blocked: {why}"
    return None


def pretool(payload: dict, v: View) -> str | None:
    tool = payload.get("tool_name") or payload.get("tool") or ""
    ti = payload.get("tool_input") or {}
    if payload.get("hook_event_name") == "beforeShellExecution" or "command" in payload and not tool:
        return check_shell(payload.get("command", ""))
    if tool in SHELL_TOOLS:
        return check_shell(ti.get("command", "") if isinstance(ti, dict) else str(ti))
    if tool in EDIT_TOOLS:
        if tool == "apply_patch":
            text = ti.get("input") or ti.get("patch") or ""
            for m in re.finditer(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", text, re.M):
                why = check_edit(str(v.root / m.group(1).strip()), v)
                if why:
                    return why
            return None
        path = ti.get("file_path") or ti.get("path") or ti.get("notebook_path") or ""
        return check_edit(path, v) if path else None
    return None


def _counter(v: View) -> Path:
    """Per user, per project and task, outside any shared temp folder (a stale count there from an
    earlier session could let a later agent stop at once)."""
    base = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "lair" / "stop-counts"
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{sha256(str(v.home) + str(v.root) + str(v.active))[:16]}"


def stop(payload: dict, v: View) -> str | None:
    """Return a reason to keep working, or None to allow stopping."""
    from . import countermeasures as cm
    if v.active and v.escalated:
        return None  # T8: an explicit escalation is an honest stop
    if not v.active:
        dirty = git(v.root, "status", "--porcelain", check=False)
        branch = git(v.root, "branch", "--show-current", check=False)
        if dirty and branch in ("main", "master"):
            return "uncommitted changes on the default branch with no lair task: claim one and run `lair start`"
        return None
    claim = cm.claim_without_evidence(payload.get("last_assistant_message", ""), v.stage)  # T1
    if claim:
        return claim
    if v.stage in ("verify", "signoff", "done", "abort"):
        return None
    counter = _counter(v)
    n = int(counter.read_text()) if counter.exists() else 0
    if n >= 5:
        return None  # do not trap the agent forever; the server-side gate still refuses the merge
    counter.write_text(str(n + 1))
    nxt = {"intake": "lair spec", "spec": "spec approval if needed, then lair prepare",
           "prepare": "submit evidence for every criterion, then lair verify",
           "rework": "fix what the rework record says, then lair verify", None: "lair status"}.get(v.stage, "lair status")
    return f"task {v.active} is at '{v.stage}'. It is not done until `lair verify` passes. Next: {nxt}."


def emit(kind: str, event: str, reason: str | None) -> int:
    if reason is None:
        return 0
    if kind == "cursor":
        if event == "stop":
            print(json.dumps({"followup_message": reason}))
        else:
            print(json.dumps({"permission": "deny", "user_message": reason, "agent_message": reason}))
        return 0
    if event == "stop":
        print(json.dumps({"decision": "block", "reason": reason}))
        return 0
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    return 0


def agent_hook(kind: str, event: str, view: View | None = None) -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        cwd = payload.get("cwd") or (payload.get("workspace_roots") or ["."])[0]
        if event == "context":  # T2: SessionStart (startup, resume, compact): re-hydrate from the chain
            from .cli import _call
            v = view or View.query(cwd)
            if v.active:
                text = _call("resume", root=str(v.root), task=v.active)["brief"]
                print(json.dumps({"hookSpecificOutput": {"hookEventName": payload.get("hook_event_name", "SessionStart"),
                                                         "additionalContext": text}}))
            return 0
        v = view or View.query(cwd)
        reason = stop(payload, v) if event == "stop" else pretool(payload, v)
    except Exception as e:  # fail closed for tool use; a broken stop hook must not trap the agent
        reason = None if event in ("stop", "context") else f"workstation hook error, blocking: {e}"
    return emit(kind, event, reason)


def git_pre_commit(repo: str = ".") -> int:
    root = Path(git(Path(repo), "rev-parse", "--show-toplevel"))
    branch = git(root, "branch", "--show-current", check=False)
    if branch in ("main", "master"):
        print("lair: no commits on the default branch; start a task (lair start)", file=sys.stderr)
        return 1
    staged = git(root, "diff", "--cached", "--name-only").splitlines()
    bad = [p for p in staged if matches_any(p, _protected(root))]
    if bad:
        print(f"lair: protected files staged: {', '.join(bad)}", file=sys.stderr)
        return 1
    return 0


def git_pre_push(repo: str = ".") -> int:
    root = Path(git(Path(repo), "rev-parse", "--show-toplevel"))
    branch = git(root, "branch", "--show-current", check=False)
    if branch in ("main", "master"):
        print("lair: push to the default branch is refused; open a pull request", file=sys.stderr)
        return 1
    return 0
