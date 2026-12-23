"""Each worked example, end to end through the CLI.

Physical and service run against a real `lair serve` process (the service owns the store; the CLI is
only a client holding a lease token). Software runs in dev mode (LAIR_DEV=1, in-process)."""
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from conftest import AT, sh

from lair import evidence as ev

EX = Path(__file__).resolve().parents[1] / "examples"
PKG = Path(__file__).resolve().parents[1]
REQUEST = "the owner's request, verbatim here, long enough"


def cli(cwd, env, *args, ok=True):
    r = subprocess.run([sys.executable, "-m", "lair", *args], cwd=cwd, env=env, capture_output=True, text=True)
    assert (r.returncode == 0) == ok, r.stdout + r.stderr
    return r.stdout + r.stderr


@pytest.fixture
def keys(tmp_path, people):
    d = tmp_path / "keys"; d.mkdir()
    for k, v in people.keys.items():
        (d / k).write_text(v)
    return d


@pytest.fixture
def service(tmp_path, home, people):
    if sys.platform == "win32":  # no AF_UNIX in multiprocessing on Windows: loopback TCP, as installed there
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); sock = f"tcp:127.0.0.1:{s.getsockname()[1]}"
    else:
        sock = str(tmp_path / "lair.sock")
    env = dict(os.environ, PYTHONPATH=str(PKG))
    env.pop("LAIR_DEV", None)
    p = subprocess.Popen([sys.executable, "-m", "lair", "serve", "--address", sock, "--home", str(home),
                          "--roster", str(people.path)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    for _ in range(100):
        if sock.startswith("tcp:"):
            try:
                __import__("socket").create_connection(("127.0.0.1", int(sock.rsplit(":", 1)[1])), 0.2).close(); break
            except OSError:
                pass
        elif Path(sock).exists():
            break
        time.sleep(0.05)
    yield dict(env, LAIR_SOCKET=sock)
    p.terminate(); p.wait(5)


@pytest.fixture
def devenv(home, people):
    e = dict(os.environ, LAIR_DEV="1", LAIR_HOME=str(home), LAIR_ROSTER=str(people.path), PYTHONPATH=str(PKG))
    return e


def owner_setup(env, keys, root, name, task, tier, cls):
    cli(root, env, "queue", "register", name, str(root), "--tier", tier, "--class", cls, "--signer", "melbin",
        "--key", str(keys / "melbin"))
    cli(root, env, "queue", "add", name, task.split("-", 1)[1], "--title", task, "--request", REQUEST,
        "--signer", "melbin", "--key", str(keys / "melbin"))
    item = json.loads(cli(root, env, "queue", "claim", "--agent", "agent-1"))["item"]
    assert item["task"] == task
    return dict(env, LAIR_LEASE=item["lease"])


def verifier(env, root, keys, signer, kind, reason=None):
    extra = ["--reason", reason] if reason else []
    payload = json.loads(cli(root, env, "payload", "--kind", kind, *extra))["payload"]
    signed = json.loads(cli(root, env, "sign", "--key", str(keys / signer), "--signer", signer,
                            "--payload", json.dumps(dict(payload, at=AT))))
    if kind == "reject":
        return cli(root, env, "reject", "--signer", signer, "--at", AT, "--reason", reason, "--signature", signed["signature"])
    return cli(root, env, "approve", "--kind", kind, "--signer", signer, "--at", AT, "--signature", signed["signature"])


def start(cwd, env, task, spec_dir):
    cli(cwd, env, "start", task)
    d = Path(cwd) / ".lair" / "tasks" / task
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy(EX / spec_dir / "spec.json", d / "spec.json")


def reading_att(people, task, crit, sub):
    h = ev._sha(ev.canonical({k: sub[k] for k in ("value", "unit", "instrument", "read_at")}).encode())
    return people.attest("asha", task, crit, "reading taken by me", h)


def test_software_example_dev_mode(repo, devenv, keys, people):
    env = owner_setup(devenv, keys, repo, "app", "app-1", "standard", "software")
    start(repo, env, "app-1", "software")
    spec = json.loads((EX / "software/spec.json").read_text())
    spec["acceptance"][0]["command"] = f'"{sys.executable}" test_app.py'
    (repo / ".lair/tasks/app-1/spec.json").write_text(json.dumps(spec))
    (repo / "test_app.py").write_text("from app import add\nassert add(2, 3) == 5\n")
    cli(repo, env, "spec")
    assert "spec-approver" in cli(repo, env, "prepare", ok=False)
    verifier(env, repo, keys, "reviewer-bot", "spec")
    cli(repo, env, "prepare")
    (repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "fix")
    cli(repo, env, "verify")
    cli(repo, env, "signoff", ok=False)
    verifier(env, repo, keys, "asha", "signoff")
    cli(repo, env, "signoff")
    assert cli(repo, env, "verify-pack", ".lair/tasks/app-1/chain.json", "--roster", str(people.path)).count("0 problem")
    assert "gh pr create" in cli(repo, env, "done")


def test_physical_example_via_service(folder, service, keys, people, tmp_path):
    env = owner_setup(service, keys, folder, "hall", "hall-1", "standard", "physical")
    start(folder, env, "hall-1", "physical")
    cli(folder, env, "spec")
    verifier(env, folder, keys, "reviewer-bot", "spec")
    cli(folder, env, "prepare")
    (tmp_path / "shelf.jpg").write_bytes(b"\xff\xd8 photo of shelf")
    cli(folder, env, "submit", "photo", "--file", str(tmp_path / "shelf.jpg"),
        "--json", json.dumps({"metadata": {"taken_at": AT, "location": "hall"}}))
    for crit, val, unit, inst in [("level", 0.4, "mm/m", "level-01"), ("load", 40.0, "kg", "scale-02")]:
        sub = {"value": val, "unit": unit, "instrument": inst, "read_at": AT}
        sub["attestation"] = reading_att(people, "hall-1", crit, sub)
        cli(folder, env, "submit", crit, "--json", json.dumps(sub))
    att = people.attest("asha", "hall-1", "studs",
                        "All four fixings are in timber studs, checked with a stud finder before loading")
    cli(folder, env, "submit", "studs", "--json", json.dumps({"attestation": att}))
    assert "scale-02 calibration was due" in cli(folder, env, "verify", ok=False)
    people.data["instruments"]["scale-02"]["calibration_due"] = "2027-06-30"; people.save()
    cli(folder, env, "verify")
    verifier(env, folder, keys, "asha", "signoff")  # asha took the readings: four eyes says no
    assert "four eyes" in cli(folder, env, "signoff", ok=False)
    verifier(env, folder, keys, "reviewer-bot", "reject", reason="the photo does not show the left bracket")
    assert json.loads(cli(folder, env, "status"))["stage"] == "rework"
    cli(folder, env, "verify")
    verifier(env, folder, keys, "reviewer-bot", "signoff")
    cli(folder, env, "signoff"); cli(folder, env, "done")
    assert "0 problem" in cli(folder, env, "verify-pack", str(folder / ".lair/tasks/hall-1/chain.json"),
                              "--roster", str(people.path))
    rep = cli(folder, env, "report")
    assert "| hall | physical | standard |" in rep
    env.pop("LAIR_LEASE")


@pytest.fixture
def bookings():
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            ok = self.path.endswith("/W-17")
            self.send_response(200); self.end_headers()
            self.wfile.write(b'{"id":"W-17","status":"confirmed"}' if ok else b'{"status":"none"}')

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_service_example_via_service(folder, service, keys, people, tmp_path, bookings):
    people.data["policy"] = {"service": {"allow_doer_reading": True}}; people.save()
    env = owner_setup(service, keys, folder, "client", "client-1", "full", "service")
    start(folder, env, "client-1", "service")
    sp = folder / ".lair/tasks/client-1/spec.json"
    sp.write_text(sp.read_text().replace("https://bookings.example.com", bookings))
    cli(folder, env, "spec")
    verifier(env, folder, keys, "asha", "spec")
    cli(folder, env, "prepare")
    cli(folder, env, "submit", "booked", "--json", json.dumps({"ref": {"id": "W-17; rm -rf /"}}))
    assert "does not match" in cli(folder, env, "verify", ok=False)
    cli(folder, env, "submit", "booked", "--json", json.dumps({"ref": {"id": "W-17"}}))
    cli(folder, env, "submit", "attendance", "--json",
        json.dumps({"value": 18, "unit": "people", "instrument": "counter", "read_at": AT}))
    (tmp_path / "feedback.pdf").write_bytes(b"%PDF feedback summary")
    h = ev._sha((tmp_path / "feedback.pdf").read_bytes())
    cli(folder, env, "submit", "feedback", "--file", str(tmp_path / "feedback.pdf"),
        "--json", json.dumps({"attestation": people.attest("ravi", "client-1", "feedback", "approved", h)}))
    att = people.attest("ravi", "client-1", "delivered", "The workshop was delivered as briefed on the agreed date")
    cli(folder, env, "submit", "delivered", "--json", json.dumps({"attestation": att}))
    cli(folder, env, "verify")
    verifier(env, folder, keys, "reviewer-bot", "signoff")
    assert "needs 2" in cli(folder, env, "signoff", ok=False)  # full tier: two, one human
    verifier(env, folder, keys, "asha", "signoff")
    cli(folder, env, "signoff"); cli(folder, env, "done")


def test_service_refuses_without_lease_and_rejects_pickle(folder, service, keys):
    from multiprocessing.connection import Client
    import pickle
    owner_setup(service, keys, folder, "x", "x-1", "basic", "service")
    env = dict(service); env.pop("LAIR_LEASE", None)
    assert "no lease" in cli(folder, env, "start", "x-1", ok=False)
    from lair.service import _addr, _family
    with Client(_addr(service["LAIR_SOCKET"]), family=_family(service["LAIR_SOCKET"])) as c:
        c.send(pickle.dumps(("not", "json")))
        assert b'"ok": false' in c.recv_bytes()
