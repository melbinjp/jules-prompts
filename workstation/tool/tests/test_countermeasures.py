"""One test group per tendency, plus the stage-machine wiring."""
import io
import json

import pytest
from conftest import REQ, sh, software_spec, sw_commit_fix, sw_to_work, write_spec, to_work

from lair import countermeasures as cm
from lair import hooks
from lair.hooks import View
from lair.core import GateError
from lair.core_util import matches_any


# T1 premature done
@pytest.mark.parametrize("msg", ["All tests pass, the task is done.", "I have finished.", "Ready for review!",
                                 "Everything is complete", "successfully implemented the fix"])
def test_t1_claims_detected_before_verify(msg):
    assert cm.claim_without_evidence(msg, "prepare")
    assert cm.claim_without_evidence(msg, "verify") is None


def test_t1_ordinary_message_passes():
    assert cm.claim_without_evidence("Tests still fail on the parser; fixing next.", "prepare") is None


def test_t1_stop_hook_blocks_claim(ws, repo):
    sw_to_work(ws, repo)
    for _ in range(6):
        hooks.stop({}, View.of(ws))  # use up generic blocks; the claim check still fires
    assert "lair verify" in hooks.stop({"last_assistant_message": "All tests pass."}, View.of(ws))


# T2 context loss
def test_t2_checkpoint_written_and_rehydrates(ws, repo):
    sw_to_work(ws, repo)
    brief = (ws.task_dir("t1") / "RESUME.md").read_text()
    assert "Stage: prepare" in brief and REQ in brief and "adds (command)" in brief
    assert "Next action" in brief


def test_t2_context_hook_injects_brief(ws, repo, monkeypatch, capsys):
    sw_to_work(ws, repo)
    monkeypatch.setenv("LAIR_DEV", "1")
    monkeypatch.setenv("LAIR_HOME", str(ws.home)); monkeypatch.setenv("LAIR_ROSTER", str(ws.roster_path))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"hook_event_name": "SessionStart", "cwd": str(repo)})))
    hooks.agent_hook("claude", "context")
    out = json.loads(capsys.readouterr().out)
    assert "Resume task t1" in out["hookSpecificOutput"]["additionalContext"]


def test_t2_brief_includes_last_failure(ws, repo):
    sw_to_work(ws, repo)
    (repo / "app.py").write_text("def add(a, b):\n    return a - b\n")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "wrong")
    with pytest.raises(GateError):
        ws.verify("t1")
    assert "Last verify failure" in cm.rehydrate(ws, "t1")


# T3 step skipping
def test_t3_edit_before_work_blocked(ws, repo):
    ws.intake("t1")
    assert hooks.check_edit(str(repo / "app.py"), View.of(ws))
    assert hooks.check_edit(str(repo / ".lair/tasks/t1/spec.json"), View.of(ws)) is None


def test_t3_edit_after_verify_blocked():
    assert "invalidate" in cm.edit_before_work("app.py", "verify")
    assert cm.edit_before_work("app.py", "prepare") is None and cm.edit_before_work("app.py", "rework") is None


# T4 weakened tests
DIFF = """diff --git a/tests/test_x.py b/tests/test_x.py
--- a/tests/test_x.py
+++ b/tests/test_x.py
-    assert parse("1") == 1
-    assert parse("x") is None
+    assert True
+@pytest.mark.skip(reason="flaky")
diff --git a/tests/test_gone.py b/tests/test_gone.py
deleted file mode 100644
diff --git a/src/app.py b/src/app.py
-    assert x
"""


def test_t4_weakening_detected():
    f = "\n".join(cm.test_weakening(DIFF))
    for needle in ["assertion that cannot fail", "test skipped", "test file deleted", "assertion(s) removed net in tests/test_x.py"]:
        assert needle in f
    assert "src/app.py" not in f


def test_t4_strengthening_passes():
    d = "diff --git a/tests/t.py b/tests/test_t.py\n-    assert f(1) == 1\n+    assert f(1) == 1\n+    assert f(2) == 2\n"
    assert cm.test_weakening(d) == []


def test_t4_wired_into_software_verify(ws, repo):
    sw_to_work(ws, repo)
    sw_commit_fix(repo)
    (repo / "test_app.py").write_text("from app import add\nassert True\n")
    sh(repo, "git", "commit", "-qam", "weaken")
    with pytest.raises(GateError, match="cannot fail"):
        ws.verify("t1")


# T5 scope drift
def test_t5_out_of_scope():
    assert cm.out_of_scope(["src/a.py", "docs/x.md"], ["src/**"], matches_any) == ["docs/x.md"]


# T6 thrashing
def test_t6_same_failure_three_times_escalates(ws, repo, people):
    sw_to_work(ws, repo)
    (repo / "app.py").write_text("def add(a, b):\n    return a - b\n")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "wrong")
    for _ in range(2):
        with pytest.raises(GateError) as e:
            ws.verify("t1")
        assert "Stopped" not in str(e.value)
    with pytest.raises(GateError, match="Stopped: the same verify failure 3 times"):
        ws.verify("t1")
    assert cm.escalated(ws, "t1")
    assert hooks.stop({}, View.of(ws)) is None  # escalated: an honest stop
    assert ws.queue().item("t1")["state"] == "needs-owner"


def test_t6_undo_redo_loop():
    e = [{"sig": s, "tree": t} for s, t in [("a", "T1"), ("b", "T2"), ("c", "T1")]]
    assert "returned to a tree" in cm.thrashing(e)
    assert cm.thrashing([{"sig": "a", "tree": "T1"}, {"sig": "b", "tree": "T2"}]) is None


# T7 hallucinated files and modules
def test_t7_unresolved_imports(tmp_path):
    (tmp_path / "helpers.py").write_text("x = 1\n")
    (tmp_path / "a.py").write_text("import os\nimport helpers\nimport totally_made_up_pkg\nfrom json import loads\n")
    (tmp_path / "b.js").write_text("import x from './real'\nconst y = require('./ghost')\n")
    (tmp_path / "real.js").write_text("export default 1\n")
    (tmp_path / "c.py").write_text("def broken(:\n")
    f = "\n".join(cm.unresolved_references(tmp_path, ["a.py", "b.js", "c.py"]))
    assert "totally_made_up_pkg" in f and "./ghost" in f and "does not parse" in f
    assert "helpers" not in f and "'os'" not in f and "./real" not in f


# T8 giving up silently
def test_t8_escalation_needs_a_reason(fws, folder):
    fws.intake("t1")
    with pytest.raises(ValueError):
        cm.escalate(fws, "t1", "stuck")
    cm.escalate(fws, "t1", "the supplier has not delivered the brackets; need a new date")
    assert "brackets" in cm.escalated(fws, "t1")["reason"]


def test_t8_escalation_moves_queue_item_to_owner(ws, repo):
    sw_to_work(ws, repo)
    cm.escalate(ws, "t1", "the API key for the payment sandbox is missing")
    rep = ws.queue().report()["items"][0]
    assert rep["state"] == "needs-owner" and "sandbox" in rep["note"]


# T9 sycophantic or self review
def test_t9_same_operator_is_not_independent(fws, folder, people, tmp_path):
    people.data["verifiers"]["reviewer-bot"]["operator"] = "op-a"  # agent-1 also runs under op-a
    people.save()
    fws.intake("t1")
    write_spec(folder, {"class": "service", "tier": "basic", "acceptance": [
        {"id": "doc", "evidence": "document", "approver_role": "client"}]})
    to_work(fws)
    from lair import evidence as ev
    p = tmp_path / "r.pdf"; p.write_bytes(b"%PDF")
    sub = ev.make_submission("document", "doc", "agent-1", {}, fws.blobs(), p)
    sub["attestation"] = people.attest("ravi", "t1", "doc", "ok", sub["sha256"])
    fws.submit("t1", sub); fws.verify("t1")
    people.signoff(fws, "t1", "reviewer-bot")
    with pytest.raises(GateError, match="same operator"):
        fws.signoff("t1")


# T10 oversized
def test_t10_oversized_spec_refused(fws, folder):
    fws.intake("t1")
    write_spec(folder, {"class": "service", "tier": "basic", "acceptance": [
        {"id": f"c{i}", "evidence": "file", "required_metadata": ["a"]} for i in range(9)]})
    with pytest.raises(GateError, match="Split it"):
        fws.spec("t1")


def test_t10_oversized_diff():
    assert cm.oversized_diff("300\t200\tsrc/a.py\n") and cm.oversized_diff("10\t0\t.lair/x\n") is None
