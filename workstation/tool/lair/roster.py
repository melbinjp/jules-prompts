"""The owner's roster as a signed file in the quality-gates repository, not machine configuration.

The owner signs roster/roster.json with their key (lair roster sign), committing roster.json and
roster.json.dsse. The service config pins the owner's public key(s) and the source: a path, or the
quality-gates git URL at a pinned ref. `lair roster sync` fetches it, checks the owner's signature
over its SHA-256, and only then writes home/roster.json, which is the only roster the service uses.
CI checks the same signature (lair verify-pack --owner-key). An unsigned or altered roster is refused,
so whoever can edit the repository or the host's config files still cannot add a verifier.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from . import dsse
from .core_util import GateError, git, sha256

TYPE = "https://lair.dev/roster/v1"


def sign(roster_file: Path, private_b64: str, signer: str) -> Path:
    data = Path(roster_file).read_bytes()
    json.loads(data)
    env = dsse.sign(private_b64, dsse.statement("roster.json", sha256(data), TYPE, {"signer": signer}))
    out = Path(str(roster_file) + ".dsse")
    out.write_text(json.dumps(env, indent=1), encoding="utf-8")
    return out


def verify(data: bytes, envelope: dict, owner_keys: list[str]) -> str:
    """Return the signer if one pinned owner key signed exactly these bytes; raise otherwise."""
    if not owner_keys:
        raise GateError("no owner key pinned (roster.owner_keys in the service config)")
    for k in owner_keys:
        try:
            st = dsse.open_envelope(envelope, k)
        except dsse.SignatureError:
            continue
        if st.get("predicateType") != TYPE or st["subject"][0]["digest"]["sha256"] != sha256(data):
            raise GateError("the roster signature covers a different roster (edited after signing)")
        return st["predicate"].get("signer", "?")
    raise GateError("the roster is not signed by a pinned owner key")


def is_git(source: str) -> bool:
    return source.startswith("git+") or source.endswith(".git") or "://" in source


def fetch(cfg: dict, home: Path) -> tuple[bytes, dict, str]:
    r = cfg.get("roster", {})
    source = r.get("source")
    if not source:
        raise GateError("no roster source configured (roster.source in the service config)")
    rel = r.get("file", "roster/roster.json")
    if is_git(source):
        if not r.get("ref"):
            raise GateError("a git roster source needs a pinned ref (roster.ref: a commit or tag)")
        url = source[4:] if source.startswith("git+") else source
        d = Path(home) / "roster-src"
        if not (d / ".git").exists():
            git(Path(home), "clone", "-q", "--no-checkout", url, str(d))
        git(d, "fetch", "-q", "--tags", "origin")
        rev = git(d, "rev-parse", f"{r['ref']}^{{commit}}")
        data = git_bytes(d, f"{rev}:{rel}")
        env = json.loads(git_bytes(d, f"{rev}:{rel}.dsse"))
        return data, env, f"{url}@{rev}"
    base = Path(source)
    f = base / rel if base.is_dir() else base
    return f.read_bytes(), json.loads(Path(str(f) + ".dsse").read_text(encoding="utf-8")), str(f)


def git_bytes(d: Path, spec: str) -> bytes:
    import subprocess
    r = subprocess.run(["git", "show", spec], cwd=d, capture_output=True)
    if r.returncode != 0:
        raise GateError(f"git show {spec}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def sync(cfg: dict, home: Path, store=None) -> dict:
    data, env, origin = fetch(cfg, home)
    signer = verify(data, env, cfg.get("roster", {}).get("owner_keys", []))
    roster = json.loads(data)
    if store is not None:
        declared = roster.get("service", {}).get("public_key")
        if declared and declared != store.public_key():
            raise GateError("the signed roster names a different service key than this service's")
    out = Path(home) / "roster.json"
    fd, tmp = tempfile.mkstemp(dir=home, prefix=".roster.")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, out)
    if store is not None:
        store.meta("roster_origin", origin)
    return {"roster": str(out), "origin": origin, "signed_by": signer, "sha256": sha256(data)}
