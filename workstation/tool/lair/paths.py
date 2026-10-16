"""Where the service keeps state, which roster it trusts and where a client finds the service.

Resolved from the one config file (config.py) at the location the platform layer gives (platform.py).
Environment overrides of home and roster apply only with LAIR_DEV=1: a dev store is signed by its own
key, which neither the service nor lair verify-pack (CI) accepts. The roster the service uses is
home/roster.json, written only by `lair roster sync` after the owner's signature on it verified.
"""
from __future__ import annotations

import os
from pathlib import Path

from . import config


def dev() -> bool:
    return os.environ.get("LAIR_DEV") == "1"


def home(cfg: dict | None = None) -> Path:
    if dev():
        return Path(os.environ.get("LAIR_HOME") or Path.home() / ".lair")
    return Path((cfg or config.service())["home"])


def roster(cfg: dict | None = None) -> Path:
    if dev():
        return Path(os.environ.get("LAIR_ROSTER") or home() / "roster.json")
    return home(cfg) / "roster.json"


def address() -> str:
    """Where a client sends requests: LAIR_SOCKET (a local socket), the client config's server URL,
    or the local service's listen address."""
    if os.environ.get("LAIR_SOCKET"):
        return os.environ["LAIR_SOCKET"]
    c = config.client()
    return c.get("server") or config.service()["listen"]
