"""Helpers shared by the core and the adapters."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path


class GateError(Exception):
    """A transition was refused. The message says why and what to do."""


def sha256(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def git(repo: Path, *args: str, check: bool = True) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    except (FileNotFoundError, NotADirectoryError) as e:
        raise GateError(f"git unavailable: {e}")
    if check and r.returncode != 0:
        raise GateError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip()


def head_tree(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD^{tree}")


def is_clean(repo: Path) -> bool:
    out = git(repo, "status", "--porcelain", "--untracked-files=normal")
    return not [l for l in out.splitlines() if not l[3:].startswith(".lair/")]


def run(cmd: str, cwd: Path, timeout: int = 1800) -> dict:
    started = time.time()
    try:
        r = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, timeout=timeout)
        code, out = r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        code, out = 124, f"timed out after {timeout}s: {e}"
    return {"command": cmd, "exit": code, "seconds": round(time.time() - started, 2),
            "output_sha256": sha256(out), "output_tail": out[-2000:]}


DEFAULT_PROTECTED = [".github/**", ".lair/config.json", ".githooks/**", ".claude/**", ".codex/**",
                     ".cursor/**", "CODEOWNERS", "AGENTS.md", ".pre-commit-config.yaml"]


def glob_to_re(pat: str) -> re.Pattern:
    i, out = 0, ""
    while i < len(pat):
        if pat[i:i + 3] == "**/":
            out += "(?:.*/)?"; i += 3; continue
        if pat[i:i + 2] == "**":
            out += ".*"; i += 2; continue
        c = pat[i]
        out += "[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)
        i += 1
    return re.compile("^" + out + "$")


def matches_any(path: str, patterns: list[str]) -> bool:
    path = path.replace("\\", "/")
    return any(glob_to_re(p).match(path) for p in patterns)
