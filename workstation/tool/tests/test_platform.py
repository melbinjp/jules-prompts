"""The platform layer: one interface, four hosts; the config file; no Windows assumptions elsewhere."""
import json
import plistlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from lair import config, paths
from lair import platform as plat

PY, CFG = "/opt/lair/venv/bin/python", Path("/etc/lair/lair.json")


@pytest.mark.parametrize("name", ["linux", "macos", "windows", "container"])
def test_every_platform_answers_the_same_questions(name):
    p = plat.get(name)
    assert p.name == name and p.system_config.name == "lair.json" and p.user_config.name == "client.json"
    assert p.home != p.system_config.parent or name == "container"
    unit = p.unit(PY, CFG)
    if name == "container":
        assert unit is None and p.install_steps(PY, CFG) == []  # the container runtime supervises
    else:
        assert "serve" in unit and str(CFG) in unit and p.service_user in unit


def test_systemd_unit_runs_as_its_own_user_with_hardening():
    u = plat.get("linux").unit(PY, CFG)
    assert "User=lair" in u and f"ExecStart={PY} -m lair serve --config {CFG}" in u
    assert "NoNewPrivileges=yes" in u and "ProtectHome=yes" in u and "UMask=0077" in u


def test_launchd_plist_is_valid():
    d = plistlib.loads(plat.get("macos").unit(PY, CFG).encode())
    assert d["UserName"] == "_lair" and d["ProgramArguments"][-2:] == ["--config", str(CFG)] and d["KeepAlive"]


def test_windows_task_xml_is_valid_and_least_privilege():
    x = plat.get("windows").unit(r"C:\lair\venv\Scripts\python.exe", Path(r"D:\cfg\lair.json"))
    root = ET.fromstring(x.replace('encoding="UTF-16"', ""))
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert root.find(".//t:UserId", ns).text == "lair-svc"
    assert root.find(".//t:RunLevel", ns).text == "LeastPrivilege"
    assert root.find(".//t:BootTrigger", ns) is not None


def test_windows_paths_follow_programdata_not_a_fixed_drive(monkeypatch):
    monkeypatch.setenv("ProgramData", "E:/PD")
    assert str(plat.get("windows").system_config).replace("\\", "/") == "E:/PD/lair/lair.json"


def test_detect(monkeypatch):
    monkeypatch.setenv("LAIR_PLATFORM", "container")
    assert plat.detect() == "container" and plat.get().home == Path("/data")
    monkeypatch.setenv("LAIR_PLATFORM", "solaris")
    with pytest.raises(ValueError):
        plat.get()


def test_one_config_file_drives_paths_and_env_cannot_move_the_roster(tmp_path, monkeypatch):
    cfg = tmp_path / "lair.json"
    cfg.write_text(json.dumps({"home": str(tmp_path / "state"), "listen": "https://0.0.0.0:8443"}))
    c = config.service(cfg)
    monkeypatch.delenv("LAIR_DEV", raising=False)
    monkeypatch.setenv("LAIR_ROSTER", "/tmp/evil.json")
    monkeypatch.setenv("LAIR_HOME", "/tmp/evil")
    assert paths.home(c) == tmp_path / "state" and paths.roster(c) == tmp_path / "state" / "roster.json"


def test_client_config_and_token(tmp_path, monkeypatch):
    (tmp_path / "tok").write_text("lair_abc\n")
    (tmp_path / "client.json").write_text(json.dumps({"server": "https://lair.example:8443",
                                                      "token_file": str(tmp_path / "tok"), "project": "hall"}))
    monkeypatch.setenv("LAIR_CONFIG", str(tmp_path / "client.json"))
    monkeypatch.delenv("LAIR_SOCKET", raising=False); monkeypatch.delenv("LAIR_TOKEN", raising=False)
    c = config.client()
    assert c["token"] == "lair_abc" and paths.address() == "https://lair.example:8443"


def test_no_hardcoded_windows_install_paths_in_code():
    root = Path(__file__).resolve().parents[1] / "lair"
    host_token = "Workspace_" + "Mel" + "bin"
    pattern = re.compile(rf"C:\\\\|Program Files|{host_token}|HKLM")
    bad = [f.name for f in root.rglob("*.py") if f.name != "platform.py"
           and pattern.search(f.read_text())]
    assert bad == []
