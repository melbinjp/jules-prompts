"""One installer core for every host. install.sh (Linux, macOS), install.ps1 (Windows) and the container
image only create a venv from the hash lock and then run:  python -m lair.installer <role> [options]

  service   write the one config file, create the service account and state folder, write the
            platform's unit (systemd, launchd, Windows task; none in a container), sync the signed
            roster, print the service key for the owner's roster.
  client    write the client config (server URL, CA, token file, default project) and render the
            agent harness files (Claude Code, Codex, Cursor, git hooks) with this host's python path.

--dry-run prints every step and writes nothing. --prefix <dir> writes every file under <dir> instead
of the real locations (packaging, tests). Commands that need an administrator are run only with
--apply; otherwise they are printed for the administrator.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from . import platform as plat

KIT = Path(__file__).resolve().parents[2]          # the kit root when run from a checkout
HARNESS = ["claude/managed-settings.json", "codex/hooks.json", "cursor/hooks.json", "githooks/pre-commit", "githooks/pre-push"]


class Plan:
    def __init__(self, dry: bool, prefix: Path | None, apply: bool):
        self.dry, self.prefix, self.apply, self.steps = dry, prefix, apply, []

    def _p(self, path: Path) -> Path:
        if not self.prefix:
            return Path(path)
        return self.prefix / str(path).replace(":", "").replace("\\", "/").lstrip("/")

    def write(self, path: Path, text: str, mode: int = 0o644) -> Path:
        p = self._p(path)
        self.steps.append(f"write {p} ({len(text)} bytes)")
        if not self.dry:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            try:
                os.chmod(p, mode)
            except OSError:
                pass
        return p

    def run(self, argv: list[str]) -> None:
        self.steps.append(("run " if self.apply and not self.dry else "admin: ") + " ".join(argv))
        if self.apply and not self.dry:
            subprocess.run(argv, check=True)


def render(text: str, python: str, home: Path, prefix_dir: Path) -> str:
    esc = lambda s: json.dumps(str(s))[1:-1]
    posix_py = python.replace("\\", "/")
    if len(posix_py) > 1 and posix_py[1] == ":":
        posix_py = "/" + posix_py[0].lower() + posix_py[2:]   # Git for Windows' sh path form
    return (text.replace("{{LAIR_PYTHON_POSIX}}", posix_py).replace("{{LAIR_PYTHON}}", esc(python))
            .replace("{{LAIR_HOME_GLOB}}", esc(str(home).replace("\\", "/") + "/**"))
            .replace("{{LAIR_PREFIX_GLOB}}", esc(str(prefix_dir).replace("\\", "/") + "/**")))


def service(a, p: plat.Platform, plan: Plan) -> dict:
    cfg_path = Path(a.config or p.system_config)
    home = Path(a.home or p.home)
    cfg = {"home": str(home), "listen": a.listen,
           "roster": {"source": a.roster_source, "ref": a.roster_ref, "file": a.roster_file,
                      "owner_keys": a.owner_key or []},
           "anchor": {"sinks": a.anchor_sink or [f"file:{home / 'anchors.jsonl'}"]},
           "workspaces": a.workspace or []}
    if a.tls_cert:
        cfg["tls"] = {"cert": a.tls_cert, "key": a.tls_key, **({"client_ca": a.client_ca} if a.client_ca else {})}
    if a.listen.startswith("https://") and not a.tls_cert:
        raise SystemExit("an https listen address needs --tls-cert and --tls-key")
    plan.write(cfg_path, json.dumps(cfg, indent=2) + "\n", 0o640)
    unit = p.unit(a.python, cfg_path)
    if unit and p.unit_path:
        plan.write(p.unit_path, unit)
    for argv in p.install_steps(a.python, cfg_path):
        plan.run(argv)
    if p.name == "container":
        plan.steps.append("container: the runtime runs `lair serve --config /config/lair.json` as user lair")
    plan.steps.append(f"then: lair roster sync --config {cfg_path}; lair service-key (add it to the signed roster)")
    return cfg


def client(a, p: plat.Platform, plan: Plan) -> dict:
    cfg = {k: v for k, v in {"server": a.server, "ca": a.ca, "token_file": a.token_file, "project": a.project,
                             "client_cert": a.client_cert, "client_key": a.client_key}.items() if v}
    plan.write(Path(a.config or p.user_config), json.dumps(cfg, indent=2) + "\n", 0o600)
    out = Path(a.harness_out or (Path(a.config or p.user_config).parent / "harness"))
    for rel in HARNESS:
        src = KIT / "harness" / rel
        if src.exists():
            plan.write(out / rel, render(src.read_text(encoding="utf-8"), a.python, Path(a.home or p.home),
                                         Path(a.python).parent.parent), 0o755 if rel.startswith("githooks") else 0o644)
    where = p.claude_managed or "the managed-settings location in Claude Code's 'Deploy managed settings' docs"
    plan.steps.append(f"admin: copy {out / 'claude/managed-settings.json'} to {where}")
    plan.steps.append(f"admin: git config --system core.hooksPath {out / 'githooks'}")
    return cfg


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m lair.installer")
    ap.add_argument("role", choices=["service", "client"])
    ap.add_argument("--platform", default=None, choices=["linux", "macos", "windows", "container"])
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--config"); ap.add_argument("--home")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--apply", action="store_true")
    ap.add_argument("--prefix")
    ap.add_argument("--listen", default="https://0.0.0.0:8443")
    ap.add_argument("--tls-cert"); ap.add_argument("--tls-key"); ap.add_argument("--client-ca")
    ap.add_argument("--roster-source"); ap.add_argument("--roster-ref"); ap.add_argument("--roster-file", default="roster/roster.json")
    ap.add_argument("--owner-key", action="append"); ap.add_argument("--anchor-sink", action="append")
    ap.add_argument("--workspace", action="append", help="a workspace root or git URL (repeatable)")
    ap.add_argument("--server"); ap.add_argument("--ca"); ap.add_argument("--token-file"); ap.add_argument("--project")
    ap.add_argument("--client-cert"); ap.add_argument("--client-key"); ap.add_argument("--harness-out")
    a = ap.parse_args(argv)
    p = plat.get(a.platform)
    plan = Plan(a.dry_run, Path(a.prefix) if a.prefix else None, a.apply)
    cfg = (service if a.role == "service" else client)(a, p, plan)
    print(json.dumps({"platform": p.name, "role": a.role, "steps": plan.steps, "config": cfg}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
