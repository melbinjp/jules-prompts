import json

import pytest
from conftest import PY, REQ, sh, software_spec, sw_commit_fix, sw_to_work, write_spec, to_work

from lair import ci
from lair.core import GateError


def to_signoff(ws, repo, people):
    sw_to_work(ws, repo); sw_commit_fix(repo)
    ws.verify("t1")
    people.signoff(ws, "t1", "reviewer-bot")
    ws.signoff("t1")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "signed chain")


def to_done(ws, repo, people):
    to_signoff(ws, repo, people)
    return ws.done("t1")


def test_software_happy_path_to_pr(ws, repo, people):
    rec = to_done(ws, repo, people)
    assert "gh pr create" in rec["data"]["adapter"]["software"]["command"]


def test_command_that_already_passes_is_refused(ws, repo):
    ws.intake("t1")
    write_spec(repo, software_spec(cmd=f'"{PY}" -c "pass"'))
    with pytest.raises(GateError, match="already pass"):
        ws.spec("t1")


def test_uncommitted_and_failing(ws, repo):
    sw_to_work(ws, repo)
    (repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
    with pytest.raises(GateError, match="commit your work"):
        ws.verify("t1")
    (repo / "app.py").write_text("def add(a, b):\n    return a - b\n")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "wrong")
    with pytest.raises(GateError, match="adds: command exits"):
        ws.verify("t1")


def test_protected_and_out_of_scope(ws, repo):
    sw_to_work(ws, repo); sw_commit_fix(repo)
    (repo / "other.py").write_text("x = 1\n")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "extra")
    with pytest.raises(GateError, match="outside spec.scope"):
        ws.verify("t1")
    (repo / ".lair" / "config.json").write_text(json.dumps({"verify": "true"}))
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "weaken")
    with pytest.raises(GateError, match="protected files changed"):
        ws.verify("t1")


def test_change_after_verify_blocks_done(ws, repo, people):
    sw_to_work(ws, repo); sw_commit_fix(repo); ws.verify("t1")
    people.signoff(ws, "t1", "reviewer-bot"); ws.signoff("t1")
    (repo / "app.py").write_text("def add(a, b):\n    return a + b  # later\n")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "sneak")
    with pytest.raises(GateError, match="changes after verify"):
        ws.done("t1")


def test_ci_reverifies_and_catches_tampering(ws, repo, people):
    to_signoff(ws, repo, people)
    assert ci.check_pack(repo, "t1", "main", people.path) == []
    cp = repo / ".lair/tasks/t1/chain.json"
    chain = json.loads(cp.read_text())
    cp.write_text(json.dumps(dict(chain, envelopes=chain["envelopes"][:-1])))  # drop the sign-off
    assert any("needs an independent sign-off" in p for p in ci.check_pack(repo, "t1", "main", people.path))


def test_ci_needs_signoff_before_merge(ws, repo, people):
    sw_to_work(ws, repo); sw_commit_fix(repo); ws.verify("t1")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "chain")
    assert any("sign-off" in p for p in ci.check_pack(repo, "t1", "main", people.path))


def test_ci_uses_base_protected_list(ws, repo, people):
    sw_to_work(ws, repo); sw_commit_fix(repo)
    cfg = repo / ".lair" / "config.json"
    cfg.write_text(json.dumps({"verify": json.loads(cfg.read_text())["verify"], "protected": []}))
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "unprotect", "--no-verify")
    with pytest.raises(GateError, match="protected"):
        ws.verify("t1")  # the local check refuses it as well


def test_ci_catches_check_that_passes_on_base(ws, repo, people):
    sw_to_work(ws, repo)
    sh(repo, "git", "stash", "-u"); sh(repo, "git", "switch", "-q", "main")
    (repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
    sh(repo, "git", "commit", "-qam", "fixed on main")
    sh(repo, "git", "switch", "-q", "task/t1"); sh(repo, "git", "merge", "-q", "main"); sh(repo, "git", "stash", "pop")
    sh(repo, "git", "add", "test_app.py", ".lair/tasks"); sh(repo, "git", "commit", "-qm", "test only")
    ws.verify("t1")
    people.signoff(ws, "t1", "reviewer-bot"); ws.signoff("t1")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "evidence")
    assert any("passes on the base" in p for p in ci.check_pack(repo, "t1", "main", people.path))
