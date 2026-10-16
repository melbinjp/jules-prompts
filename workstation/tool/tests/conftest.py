import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lair import evidence as ev  # noqa: E402
from lair import policy  # noqa: E402
from lair.core import Workstation, approval_payload  # noqa: E402
from lair.queue import Queue, owner_payload  # noqa: E402
from lair.store import Store  # noqa: E402

PY = sys.executable
REQ = "Add a function add(a, b) that returns the sum, with a test."
AT = "2026-10-16T12:00:00"


def sh(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


class People:
    """The owner's roster: owner Melbin; verifiers Asha (human inspector), a reviewer bot, client Ravi;
    doer agents agent-1 and agent-2 (agents, never verifiers); instruments; the service key."""

    def __init__(self, path: Path):
        self.path, self.keys = path, {}
        self.data = {"verifiers": {}, "agents": {"agent-1": {"operator": "op-a"}, "agent-2": {"operator": "op-b"}},
                     "instruments": {
                         "level-01": {"kind": "digital level", "calibration_due": "2027-01-31", "certificate": "CAL-881"},
                         "level-02": {"kind": "rough level", "calibration_due": "2027-01-31", "certificate": "CAL-882",
                                      "uncertainty": 0.3},
                         "scale-02": {"kind": "load scale", "calibration_due": "2026-01-31", "certificate": "CAL-120"},
                         "nocert": {"kind": "level", "calibration_due": "2027-01-31"},
                         "counter": {"kind": "door count", "calibration_due": "2099-12-31", "certificate": "n/a"}},
                     "policy": {}}
        for vid, kind, roles in [("melbin", "human", ["owner"]),
                                 ("asha", "human", ["inspector", "signoff", "verifier", "spec-approver"]),
                                 ("reviewer-bot", "agent", ["signoff", "verifier", "spec-approver"]),
                                 ("ravi", "human", ["client", "signoff"])]:
            priv, pub = ev.new_keypair()
            self.keys[vid] = priv
            self.data["verifiers"][vid] = {"kind": kind, "roles": roles, "public_key": pub}
        self.keys["agent-1"], _ = ev.new_keypair()  # a doer's own key: not in the verifier roster
        self.save()

    def save(self):
        self.path.write_text(json.dumps(self.data))

    def service(self, pub):
        self.data["service"] = {"public_key": pub}
        self.save()

    def owner(self, payload):
        p = dict(payload, signer="melbin")
        return {"signer": "melbin", "signature": ev.sign(self.keys["melbin"], p)}

    def attest(self, signer, task, criterion, statement, subject=""):
        payload = ev.attestation_payload(task, criterion, statement, signer, AT, subject)
        return {"signer": signer, "at": AT, "statement": statement, "signature": ev.sign(self.keys[signer], payload)}

    def approve(self, ws, task, kind, signer, subject=None):
        subject = subject or ws.subject(task, kind)[0]
        ws.add_approval(task, kind, signer, AT, ev.sign(self.keys[signer], approval_payload(kind, task, subject, signer, AT)))

    def signoff(self, ws, task, signer, pack_sha=None):
        self.approve(ws, task, "signoff", signer, pack_sha)

    def reject(self, ws, task, signer, reason):
        subject = ws.subject(task, "signoff")[0]
        sig = ev.sign(self.keys[signer], approval_payload("reject", task, subject, signer, AT, reason=reason))
        return ws.reject(task, signer, AT, reason, sig)


def enrol(people, home, root, name, tier="basic", cls="hybrid", task="t1", agent="agent-1", request=REQ):
    q = Queue(home, people.path)
    q.register(name, str(root), tier, cls, people.owner(owner_payload("register", name=name, path=str(root),
                                                                      tier=tier, cls=cls)))
    q.add(name, task, "add", request, people.owner(owner_payload("add", project=name, issue=task, title="add",
                                                                 request=request, priority=50, task=task)), task=task)
    return q, q.claim(agent)["lease"]


@pytest.fixture(autouse=True)
def _private_cache(tmp_path, monkeypatch):
    """Per-test user cache (hook counters), so no state leaks between runs or into the real profile."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "cache"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def people(tmp_path, home):
    p = People(tmp_path / "roster.json")
    p.service(Store(home).public_key())
    return p


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "project"
    d.mkdir()
    return d


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    sh(r, "git", "init", "-q", "-b", "main")
    sh(r, "git", "config", "user.email", "t@example.com")
    sh(r, "git", "config", "user.name", "t")
    (r / ".lair").mkdir()
    (r / ".lair" / "config.json").write_text(json.dumps({"verify": f'"{PY}" -c "import app"'}))
    (r / ".gitignore").write_text("__pycache__/\n")
    (r / "app.py").write_text("def add(a, b):\n    return 0\n")
    sh(r, "git", "add", "-A"); sh(r, "git", "commit", "-qm", "init")
    return r


def _ws(root, home, people, lease):
    ws = Workstation.open(root, home, people.path, lease)
    ws.people = people
    return ws


@pytest.fixture
def ws(repo, home, people):
    _, lease = enrol(people, home, repo, "repo", cls="software")
    return _ws(repo, home, people, lease)


@pytest.fixture
def fws(folder, home, people):
    _, lease = enrol(people, home, folder, "proj")
    return _ws(folder, home, people, lease)


def write_spec(root, spec, task="t1"):
    d = root / ".lair" / "tasks" / task
    d.mkdir(parents=True, exist_ok=True)
    (d / "spec.json").write_text(json.dumps(spec))


def to_work(ws, task="t1", approver="asha"):
    """spec -> (spec approval where the tier needs it) -> prepare."""
    ws.spec(task)
    spec = ws.spec_of(ws.verify_chain(task))
    if policy.spec_needs_approval(ws.roster(), ws.classes(spec), spec["tier"]):
        ws.people.approve(ws, task, "spec", approver)
    ws.prepare(task)


def software_spec(cmd=None, tier="basic"):
    return {"class": "software", "tier": tier, "goal": "add works",
            "scope": {"paths": ["app.py", "test_app.py"]}, "tests": ["test_app.py"],
            "acceptance": [{"id": "adds", "evidence": "command", "command": cmd or f'"{PY}" test_app.py'}]}


def sw_to_work(ws, repo, spec=None):
    ws.intake("t1")
    write_spec(repo, spec or software_spec())
    (repo / "test_app.py").write_text("from app import add\nassert add(2, 3) == 5\n")
    to_work(ws)


def sw_commit_fix(repo):
    (repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
    sh(repo, "git", "add", "app.py", "test_app.py", ".lair/tasks")
    sh(repo, "git", "commit", "-qm", "fix")
