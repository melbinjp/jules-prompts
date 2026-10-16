"""One portable config file, the same keys on every host. The platform layer only says where it is.

Service config (lair serve --config <file>; default: the platform's system path):
  {"home": "<state folder; default: the platform's>",
   "listen": "https://0.0.0.0:8443" | "http://127.0.0.1:8080" | "unix:/run/lair/lair.sock" | "tcp:127.0.0.1:47321",
   "tls": {"cert": "...", "key": "...", "client_ca": "<optional: require client certificates (mTLS)>"},
   "roster": {"source": "<path, or git URL of the quality-gates repo>", "ref": "<commit or tag>",
              "file": "roster/roster.json", "owner_keys": ["<owner public key(s) the roster must be signed by>"]},
   "anchor": {"sinks": ["file:/mnt/replicated/lair-anchors.jsonl", "git+https://.../anchors.git"]},
   "workspaces": ["<local roots or git URLs the service may hold projects in>"]}

Client config (agents, verifiers, the owner; LAIR_CONFIG or the platform's user path):
  {"server": "https://lair.example.net:8443", "ca": "<CA bundle>", "token_file": "<file with the token>",
   "client_cert": "...", "client_key": "...", "project": "<default project name>"}
A client config cannot weaken anything: the service checks every request, and records it signs are
accepted only if the service key is the one in the owner's signed roster.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import platform as plat
from .core_util import GateError


def _read(p: Path) -> dict:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise GateError(f"{p}: not valid JSON ({e})")


def service(path: str | Path | None = None) -> dict:
    p = Path(path) if path else plat.get().system_config
    c = _read(p)
    c.setdefault("home", str(plat.get().home))
    c.setdefault("listen", "unix:/run/lair/lair.sock" if plat.detect() in ("linux", "macos") else "tcp:127.0.0.1:47321")
    c.setdefault("roster", {})
    c.setdefault("anchor", {"sinks": []})
    c.setdefault("workspaces", [])
    c["_path"] = str(p)
    return c


def client() -> dict:
    p = Path(os.environ.get("LAIR_CONFIG") or plat.get().user_config)
    c = _read(p)
    if os.environ.get("LAIR_SERVER"):
        c["server"] = os.environ["LAIR_SERVER"]
    if os.environ.get("LAIR_TOKEN"):
        c["token"] = os.environ["LAIR_TOKEN"]
    elif c.get("token_file"):
        c["token"] = Path(c["token_file"]).expanduser().read_text().strip()
    return c
