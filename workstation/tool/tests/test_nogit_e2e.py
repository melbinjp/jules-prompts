"""A hardware project and an ops project end to end with no git anywhere: no repository, no GitHub,
no CI. The service runs as its own process over HTTPS from one config file; the projects are held by
the service; evidence (readings, a photo, a document, attestations) is uploaded and stored by hash; the
anchor goes to an append-only file; agent, verifiers and owner each use their own client token."""
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import AT
from tlsutil import make_pki

from lair import evidence as ev
from lair import roster as ro
from lair.store import Store

PKG = Path(__file__).resolve().parents[1]
REQ = "the owner's request, verbatim here, long enough to count"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def world(tmp_path, people, home):
    if sys.platform == "win32":  # python's own folder and System32 (for the shell): no git there
        path = os.pathsep.join([str(Path(sys.executable).parent), os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")])
    else:
        nogit = tmp_path / "bin"; nogit.mkdir()
        os.symlink(sys.executable, nogit / "python3")
        os.symlink("/bin/sh", nogit / "sh")
        path = str(nogit)  # only python and sh: git cannot be found
    assert shutil.which("git", path=path) is None
    pki = make_pki(tmp_path / "pki")
    qg = tmp_path / "quality-gates" / "roster"; qg.mkdir(parents=True)
    people.data["policy"] = {"service": {"allow_doer_reading": True}}
    people.service(Store(home).public_key())
    (qg / "roster.json").write_text(people.path.read_text())
    ro.sign(qg / "roster.json", people.keys["melbin"], "melbin")
    url = f"https://127.0.0.1:{free_port()}"
    cfg = tmp_path / "lair.json"
    cfg.write_text(json.dumps({"home": str(home), "listen": url, "tls": {"cert": pki["cert"], "key": pki["key"]},
                               "roster": {"source": str(qg / "roster.json"),
                                          "owner_keys": [people.data["verifiers"]["melbin"]["public_key"]]},
                               "anchor": {"sinks": [f"file:{tmp_path / 'replica' / 'anchors.jsonl'}"]}}))
    base = {"PATH": path, "PYTHONPATH": str(PKG), "HOME": str(tmp_path), "USERPROFILE": str(tmp_path),
            "LAIR_PLATFORM": "linux", **{k: os.environ[k] for k in ("SystemRoot", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA") if k in os.environ}}
    run = lambda env, *a: subprocess.run([sys.executable, "-m", "lair", *a], env=env, capture_output=True, text=True)
    toks = {}
    for name, role in [("agent-1", "agent"), ("melbin", "owner"), ("asha", "verifier"),
                       ("reviewer-bot", "verifier"), ("ravi", "verifier"), ("ops", "ops")]:
        r = run(base, "token", "issue", "--name", name, "--role", role, "--config", str(cfg))
        assert r.returncode == 0, r.stderr
        (tmp_path / f"{name}.tok").write_text(json.loads(r.stdout)["token"])
    keys = tmp_path / "keys"; keys.mkdir()
    for k, v in people.keys.items():
        (keys / k).write_text(v)
    svc = subprocess.Popen([sys.executable, "-m", "lair", "serve", "--config", str(cfg)], env=base,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", int(url.rsplit(":", 1)[1])), 0.2).close(); break
        except OSError:
            time.sleep(0.1)
    def client(name, cwd):
        c = tmp_path / f"{name}.client.json"
        c.write_text(json.dumps({"server": url, "ca": pki["ca"], "token_file": str(tmp_path / f"{name}.tok")}))
        env = dict(base, LAIR_CONFIG=str(c))
        def call(*a, ok=True):
            r = subprocess.run([sys.executable, "-m", "lair", *a], cwd=cwd, env=env, capture_output=True, text=True)
            assert (r.returncode == 0) == ok, (a, r.stdout, r.stderr)
            return r.stdout + r.stderr
        call.env = env
        return call
    yield {"client": client, "keys": keys, "tmp": tmp_path, "people": people, "home": home, "svc": svc}
    svc.terminate(); svc.wait(5)


def sign_as(w, who, task, project, kind, reason=None):
    c = w["client"](who, w["tmp"])
    extra = ["--reason", reason] if reason else []
    payload = json.loads(c("--project", project, "payload", "--task", task, "--kind", kind, *extra))["payload"]
    sig = ev.sign(w["people"].keys[who], dict(payload, signer=who, at=AT))
    if kind == "reject":
        return c("--project", project, "reject", "--task", task, "--signer", who, "--at", AT, "--reason", reason, "--signature", sig)
    return c("--project", project, "approve", "--task", task, "--kind", kind, "--signer", who, "--at", AT, "--signature", sig)


def owner_adds(w, project, cls, tier, issue):
    o = w["client"]("melbin", w["tmp"])
    o("queue", "register", project, "-", "--tier", tier, "--class", cls, "--signer", "melbin", "--key", str(w["keys"] / "melbin"))
    o("queue", "add", project, issue, "--title", f"{project} {issue}", "--request", REQ,
      "--signer", "melbin", "--key", str(w["keys"] / "melbin"))


def agent_claims(w, workdir):
    a = w["client"]("agent-1", workdir)
    lease = json.loads(a("queue", "claim", "--agent", "agent-1"))["item"]["lease"]
    a.env["LAIR_LEASE"] = lease
    return a


def test_hardware_project_without_git(world, tmp_path):
    w = world
    owner_adds(w, "hall", "physical", "standard", "1")
    desk = tmp_path / "agent-desk"; desk.mkdir()  # the agent's scratch folder on any machine; not a repo
    a = agent_claims(w, desk)
    P = ["--project", "hall"]
    a(*P, "start", "hall-1")
    (desk / ".lair/tasks/hall-1").mkdir(parents=True)
    spec = json.loads((PKG / "examples/physical/spec.json").read_text())
    (desk / ".lair/tasks/hall-1/spec.json").write_text(json.dumps(spec))
    a(*P, "spec", "hall-1")
    sign_as(w, "reviewer-bot", "hall-1", "hall", "spec")
    a(*P, "prepare", "hall-1")
    photo = desk / "shelf.jpg"; photo.write_bytes(b"\xff\xd8 shelf photo")
    a(*P, "submit", "photo", "--task", "hall-1", "--file", str(photo),
      "--json", json.dumps({"metadata": {"taken_at": AT, "location": "hall"}}))
    w["people"].data["instruments"]["scale-02"]["calibration_due"] = "2027-06-30"
    for crit, val, unit, inst in [("level", 0.4, "mm/m", "level-01"), ("load", 40.0, "kg", "scale-02")]:
        sub = {"value": val, "unit": unit, "instrument": inst, "read_at": AT}
        h = ev._sha(ev.canonical({k: sub[k] for k in ("value", "unit", "instrument", "read_at")}).encode())
        sub["attestation"] = w["people"].attest("asha", "hall-1", crit, "reading taken by me", h)
        a(*P, "submit", crit, "--task", "hall-1", "--json", json.dumps(sub))
    att = w["people"].attest("asha", "hall-1", "studs",
                             "All four fixings are in timber studs, checked with a stud finder before loading")
    a(*P, "submit", "studs", "--task", "hall-1", "--json", json.dumps({"attestation": att}))
    assert "scale-02 calibration was due" in a(*P, "verify", "hall-1", ok=False)  # the service's roster rules
    # the owner fixes the roster in quality-gates, re-signs, the service re-syncs (here: restart-free sync)
    qg = tmp_path / "quality-gates" / "roster" / "roster.json"
    d = json.loads(qg.read_text()); d["instruments"]["scale-02"]["calibration_due"] = "2027-06-30"
    qg.write_text(json.dumps(d)); ro.sign(qg, w["people"].keys["melbin"], "melbin")
    r = subprocess.run([sys.executable, "-m", "lair", "roster", "sync", "--config", str(tmp_path / "lair.json")],
                       env=dict(a.env), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    a(*P, "verify", "hall-1")
    sign_as(w, "reviewer-bot", "hall-1", "hall", "signoff")
    a(*P, "signoff", "hall-1"); a(*P, "done", "hall-1")
    chain = desk / ".lair/tasks/hall-1/chain.json"
    assert chain.exists()  # the client keeps a copy; the service holds the original
    v = subprocess.run([sys.executable, "-m", "lair", "verify-pack", str(chain), "--roster", str(qg)],
                       env=a.env, capture_output=True, text=True)
    assert "0 problem" in v.stdout + v.stderr
    blob = ev._sha(photo.read_bytes())
    assert any(blob in p.name or blob in str(p) for p in (w["home"] / "blobs").rglob("*"))  # content-addressed
    ops = w["client"]("ops", tmp_path)
    assert json.loads(ops("anchor"))["sinks"] == [f"file:{tmp_path / 'replica' / 'anchors.jsonl'}"]
    line = (tmp_path / "replica" / "anchors.jsonl").read_text().splitlines()[-1]
    assert json.loads(line)["payloadType"] == "application/vnd.in-toto+json"
    assert "no findings" in ops("watchdog")
    rep = json.loads(w["client"]("melbin", tmp_path)("report", "--json"))
    assert rep["projects"]["hall"]["location"] == "service-held" and rep["projects"]["hall"]["done"] == 1


def test_ops_project_without_git(world, tmp_path):
    w = world
    owner_adds(w, "workshop", "service", "full", "1")
    desk = tmp_path / "ops-desk"; desk.mkdir()
    a = agent_claims(w, desk)
    P = ["--project", "workshop"]
    a(*P, "start", "workshop-1")
    spec = {"class": "service", "tier": "full", "goal": "A half-day workshop delivered on the agreed date",
            "acceptance": [
                {"id": "attendance", "evidence": "measurement", "quantity": "attendees counted at the door",
                 "unit": "people", "target": 20, "tolerance": 5, "independent_reading": False},
                {"id": "feedback", "evidence": "document", "approver_role": "client"},
                {"id": "delivered", "evidence": "attestation", "role": "client",
                 "statement": "The workshop was delivered as briefed on the agreed date",
                 "why_not_deterministic": "delivery against the brief is the client's judgement"}]}
    (desk / ".lair/tasks/workshop-1").mkdir(parents=True)
    (desk / ".lair/tasks/workshop-1/spec.json").write_text(json.dumps(spec))
    a(*P, "spec", "workshop-1")
    assert "spec-approver" in a(*P, "prepare", "workshop-1", ok=False)
    sign_as(w, "asha", "workshop-1", "workshop", "spec")
    a(*P, "prepare", "workshop-1")
    a(*P, "submit", "attendance", "--task", "workshop-1",
      "--json", json.dumps({"value": 18, "unit": "people", "instrument": "counter", "read_at": AT}))
    doc = desk / "feedback.pdf"; doc.write_bytes(b"%PDF feedback summary")
    h = ev._sha(doc.read_bytes())
    a(*P, "submit", "feedback", "--task", "workshop-1", "--file", str(doc),
      "--json", json.dumps({"attestation": w["people"].attest("ravi", "workshop-1", "feedback", "approved", h)}))
    att = w["people"].attest("ravi", "workshop-1", "delivered", "The workshop was delivered as briefed on the agreed date")
    a(*P, "submit", "delivered", "--task", "workshop-1", "--json", json.dumps({"attestation": att}))
    a(*P, "verify", "workshop-1")
    sign_as(w, "reviewer-bot", "workshop-1", "workshop", "reject", reason="feedback summary misses the action list")
    assert json.loads(a(*P, "status", "workshop-1"))["stage"] == "rework"
    a(*P, "verify", "workshop-1")
    sign_as(w, "reviewer-bot", "workshop-1", "workshop", "signoff")
    assert "needs 2" in a(*P, "signoff", "workshop-1", ok=False)
    sign_as(w, "asha", "workshop-1", "workshop", "signoff")
    a(*P, "signoff", "workshop-1"); a(*P, "done", "workshop-1")
    rep = json.loads(w["client"]("melbin", tmp_path)("report", "--json"))
    assert rep["projects"]["workshop"]["location"] == "service-held"
    assert rep["projects"]["workshop"]["rework_rate"] == 1.0
