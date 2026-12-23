"""Anchor the newest head hash of every task off the box, and check the store still extends it.

An anchor is one signed DSSE statement of all heads. It goes to one or more sinks:
  file:<path>   appended as one JSON line to an append-only log; put it on storage the service host
                cannot rewrite (a replicated or WORM bucket mount, a NAS snapshot share, a second host)
  git+<url>     (or a bare git URL) committed to branch lair-anchors, tagged lair-anchor-<UTC>, pushed
  -             returned in the result, for piping to any store (lair anchor --remote - | upload ...)
No sink needs git except the git one. A later check fetches the
newest anchor: every anchored head must still be in its task's chain. A rewritten or deleted chain,
even one re-signed with a stolen service key, cannot reproduce hashes already published.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import dsse
from .core_util import GateError, canonical, git, sha256

BRANCH = "lair-anchors"
TYPE = "https://lair.dev/anchor/v1"


def _repo(home: Path, remote: str) -> Path:
    d = home / "anchor-repo"
    if not (d / ".git").exists():
        d.mkdir(parents=True, exist_ok=True)
        git(d, "init", "-q", "-b", BRANCH)
        git(d, "config", "user.email", "lair@localhost")
        git(d, "config", "user.name", "lair service")
    if git(d, "remote", "get-url", "origin", check=False) != remote:
        git(d, "remote", "remove", "origin", check=False)
        git(d, "remote", "add", "origin", remote)
    return d


def _sinks(remote) -> list[str]:
    return [remote] if isinstance(remote, str) else list(remote or [])


def anchor(store, remote) -> dict:
    sinks = _sinks(remote)
    if not sinks:
        raise GateError("no anchor sink configured (anchor.sinks in the service config, or --remote)")
    heads = store.heads()
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    body = {"at": stamp, "heads": heads}
    digest = sha256(canonical(body))
    env = dsse.sign(store.private_key(), dsse.statement("lair:anchor", digest, TYPE, body))
    tag = f"lair-anchor-{stamp}-{digest[:8]}"
    out = {"at": stamp, "tasks": len(heads), "tag": tag, "sinks": []}
    for sink in sinks:
        if sink == "-":
            out["envelope"] = env
        elif sink.startswith("file:"):
            path = Path(sink[5:])
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(env, separators=(",", ":")) + "\n")
                f.flush()
                os.fsync(f.fileno())
        else:
            _git_anchor(store, sink[4:] if sink.startswith("git+") else sink, env, stamp, heads, tag)
        out["sinks"].append(sink)
    store.meta("last_anchor", stamp)
    return out


def _git_anchor(store, remote, env, stamp, heads, tag) -> None:
    d = _repo(store.home, remote)
    git(d, "fetch", "-q", "origin", BRANCH, check=False)
    if git(d, "rev-parse", "--verify", "-q", f"origin/{BRANCH}", check=False):
        git(d, "reset", "-q", "--hard", f"origin/{BRANCH}")
    (d / "anchor.json").write_text(json.dumps(env, indent=1), encoding="utf-8")
    git(d, "add", "anchor.json")
    git(d, "commit", "-q", "--allow-empty", "-m", f"lair anchor {stamp}: {len(heads)} task(s)")
    if not git(d, "tag", "--list", tag):
        git(d, "tag", tag)
    git(d, "push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}", f"refs/tags/{tag}")


def _latest(store, sink: str) -> str | None:
    if sink.startswith("file:"):
        try:
            lines = [l for l in Path(sink[5:]).read_text(encoding="utf-8").splitlines() if l.strip()]
        except FileNotFoundError:
            return None
        return lines[-1] if lines else None
    remote = sink[4:] if sink.startswith("git+") else sink
    d = _repo(store.home, remote)
    try:
        git(d, "fetch", "-q", "origin", BRANCH)
        return git(d, "show", f"origin/{BRANCH}:anchor.json")
    except GateError:
        return None


def check(store, remote, public_key: str) -> list[str]:
    out = []
    for sink in _sinks(remote):
        if sink != "-":
            out += [f"{sink}: {x}" for x in _check_one(store, sink, public_key)]
    return out


def _check_one(store, sink: str, public_key: str) -> list[str]:
    raw = _latest(store, sink)
    if raw is None:
        return ["no anchor found at the sink; run lair anchor"]
    try:
        heads = dsse.open_envelope(json.loads(raw), public_key)["predicate"]["heads"]
    except (dsse.SignatureError, ValueError, KeyError) as e:
        return [f"the remote anchor does not verify: {e}"]
    out = []
    for key, h in heads.items():
        root_key, task = key.split("/", 1)
        hashes = []
        for env in store.envelopes(root_key, task):
            try:
                hashes.append(dsse.open_envelope(env, public_key)["subject"][0]["digest"]["sha256"])
            except dsse.SignatureError:
                hashes.append(None)
        if h not in hashes:
            out.append(f"{key}: the anchored head {h[:12]} is no longer in the chain (rewritten or deleted)")
    return out
