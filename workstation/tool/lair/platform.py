"""The platform layer: where things live and how the service is supervised, behind one interface.

Everything else in lair is plain Python and identical on every host. Only this module knows that
Linux uses systemd, macOS launchd, Windows a boot-time scheduled task under a service account, and a
container nothing at all (the container runtime supervises the process). Each platform answers the
same questions: where the system config, the state and the client config live, which account runs
the service, and the text of the unit that starts `lair serve --config <file>`.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class Platform:
    name: str
    system_config: Path          # the service's config; owned by an administrator, read by the service
    home: Path                   # the service's state (store, key, blobs); only the service account
    user_config: Path            # a client's config: server URL, CA, token file. Not security-critical
    service_user: str = "lair"
    unit_path: Path | None = None
    claude_managed: str | None = None   # only where verified in Claude Code's docs; else the installer says where to look

    def unit(self, python: str, config: Path) -> str | None:
        return None

    def install_steps(self, python: str, config: Path) -> list[list[str]]:
        """Commands an administrator runs to create the account and start the unit (argv lists)."""
        return []


class Linux(Platform):
    def unit(self, python, config):
        return f"""[Unit]
Description=lair service (owns the signed task state)
After=network-online.target

[Service]
User={self.service_user}
Group={self.service_user}
ExecStart={python} -m lair serve --config {config}
Restart=on-failure
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths={self.home}
StateDirectory=lair
UMask=0077

[Install]
WantedBy=multi-user.target
"""

    def install_steps(self, python, config):
        return [["useradd", "--system", "--home-dir", str(self.home), "--shell", "/usr/sbin/nologin",
                 self.service_user],
                ["install", "-d", "-m", "0700", "-o", self.service_user, "-g", self.service_user, str(self.home)],
                ["systemctl", "daemon-reload"], ["systemctl", "enable", "--now", "lair.service"]]


class MacOS(Platform):
    def unit(self, python, config):
        args = "".join(f"<string>{escape(x)}</string>" for x in (python, "-m", "lair", "serve", "--config", str(config)))
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>dev.lair.service</string>
<key>ProgramArguments</key><array>{args}</array>
<key>UserName</key><string>{self.service_user}</string>
<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
<key>Umask</key><integer>63</integer>
</dict></plist>
"""

    def install_steps(self, python, config):
        # dscl creates a hidden role account; the UID is chosen by the installer core at run time
        return [["dscl", ".", "-create", f"/Users/{self.service_user}"],
                ["dscl", ".", "-create", f"/Users/{self.service_user}", "UserShell", "/usr/bin/false"],
                ["dscl", ".", "-create", f"/Users/{self.service_user}", "IsHidden", "1"],
                ["install", "-d", "-m", "0700", "-o", self.service_user, str(self.home)],
                ["launchctl", "bootstrap", "system", str(self.unit_path)]]


class Windows(Platform):
    def unit(self, python, config):
        """Task Scheduler XML: at boot, as the service account, restart on failure. Imported with
        schtasks /Create /XML; the account's password is entered by the administrator at install."""
        return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers><BootTrigger><Enabled>true</Enabled></BootTrigger></Triggers>
  <Principals><Principal id="svc"><UserId>{escape(self.service_user)}</UserId><LogonType>Password</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries></Settings>
  <Actions Context="svc"><Exec><Command>{escape(python)}</Command><Arguments>-m lair serve --config "{escape(str(config))}"</Arguments></Exec></Actions>
</Task>
"""

    def install_steps(self, python, config):
        h = str(self.home)
        return [["net", "user", self.service_user, "/add", "/random"],  # prints the generated password once
                ["icacls", h, "/inheritance:r", "/grant:r", f"{self.service_user}:(OI)(CI)F",
                 "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"],
                ["schtasks", "/Create", "/TN", "lair-service", "/XML", str(self.unit_path), "/RU", self.service_user,
                 "/RP", "*"]]


class Container(Platform):
    """The image runs lair serve as an unprivileged user; /data is its volume, /config read-only."""


def _win_base(var: str, default: str) -> Path:
    return Path(os.environ.get(var) or default)


def get(name: str | None = None) -> Platform:
    name = name or detect()
    if name == "linux":
        return Linux("linux", Path("/etc/lair/lair.json"), Path("/var/lib/lair"),
                     Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "lair" / "client.json",
                     unit_path=Path("/etc/systemd/system/lair.service"))
    if name == "macos":
        return MacOS("macos", Path("/Library/Application Support/lair/lair.json"), Path("/Library/Application Support/lair/data"),
                     Path.home() / "Library" / "Application Support" / "lair" / "client.json", service_user="_lair",
                     unit_path=Path("/Library/LaunchDaemons/dev.lair.service.plist"))
    if name == "windows":
        pd = _win_base("ProgramData", r"C:\ProgramData") / "lair"
        return Windows("windows", pd / "lair.json", pd / "data",
                       _win_base("APPDATA", str(Path.home() / "AppData" / "Roaming")) / "lair" / "client.json",
                       service_user="lair-svc", unit_path=pd / "lair-service.xml",
                       claude_managed=str(_win_base("ProgramFiles", r"C:\Program Files") / "ClaudeCode" / "managed-settings.json"))
    if name == "container":
        return Container("container", Path("/config/lair.json"), Path("/data"), Path("/config/client.json"))
    raise ValueError(f"unknown platform {name}; have linux, macos, windows, container")


def detect() -> str:
    if os.environ.get("LAIR_PLATFORM"):
        return os.environ["LAIR_PLATFORM"]
    if Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
        return "container"
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
