"""The shared installer core: the same plan on every platform, written under a prefix, nothing run."""
import json
import plistlib

import pytest

from lair import installer

SIGNED = ["--roster-source", "git+https://github.com/owner/quality-gates.git", "--roster-ref", "abc123",
          "--owner-key", "OWNERPUB", "--tls-cert", "/c/tls.crt", "--tls-key", "/c/tls.key"]


@pytest.mark.parametrize("plat", ["linux", "macos", "windows", "container"])
def test_service_plan(tmp_path, plat, capsys):
    installer.main(["service", "--platform", plat, "--prefix", str(tmp_path), "--python", "/opt/py", *SIGNED,
                    "--workspace", "/srv/projects", "--workspace", "git+https://github.com/owner/"])
    out = json.loads(capsys.readouterr().out)
    cfgs = list(tmp_path.rglob("lair.json"))
    assert len(cfgs) == 1
    cfg = json.loads(cfgs[0].read_text())
    assert cfg["roster"]["owner_keys"] == ["OWNERPUB"] and cfg["listen"].startswith("https://")
    assert cfg["workspaces"] == ["/srv/projects", "git+https://github.com/owner/"]
    assert cfg["anchor"]["sinks"][0].startswith("file:")  # default anchor needs no git
    units = [p for p in tmp_path.rglob("*") if p.name in ("lair.service", "dev.lair.service.plist", "lair-service.xml")]
    assert (len(units) == 0) == (plat == "container")
    if plat == "macos":
        plistlib.loads(units[0].read_bytes())
    assert all(s.startswith(("write", "admin:", "container:", "then:")) for s in out["steps"])  # nothing ran


def test_https_needs_tls(tmp_path):
    with pytest.raises(SystemExit):
        installer.main(["service", "--platform", "linux", "--prefix", str(tmp_path), "--dry-run"])


def test_dry_run_writes_nothing(tmp_path, capsys):
    installer.main(["service", "--platform", "linux", "--prefix", str(tmp_path), "--dry-run", *SIGNED])
    assert not any(tmp_path.rglob("*.json"))


@pytest.mark.parametrize("plat,py", [("linux", "/opt/lair/venv/bin/python"),
                                     ("windows", r"D:\tools\lair\venv\Scripts\python.exe")])
def test_client_renders_harness_for_this_host(tmp_path, plat, py, capsys):
    installer.main(["client", "--platform", plat, "--prefix", str(tmp_path), "--python", py,
                    "--server", "https://lair.example:8443", "--token-file", "~/.lair-token", "--project", "hall",
                    "--harness-out", "/h"])
    files = {p.relative_to(tmp_path).as_posix(): p for p in tmp_path.rglob("*") if p.is_file()}
    claude = json.loads(next(v for k, v in files.items() if k.endswith("claude/managed-settings.json")).read_text())
    cmds = [h["command"] for e in claude["hooks"].values() for m in e for h in m["hooks"]]
    assert cmds and all(c == py for c in cmds)
    for k, v in files.items():
        assert "{{" not in v.read_text(), k
        if k.endswith(".json"):
            json.loads(v.read_text())
    hook = next(v for k, v in files.items() if k.endswith("githooks/pre-commit")).read_text()
    assert ("/d/tools/lair" in hook) if plat == "windows" else (py in hook)
    steps = json.loads(capsys.readouterr().out)["steps"]
    assert any("ClaudeCode" in s for s in steps) == (plat == "windows")
