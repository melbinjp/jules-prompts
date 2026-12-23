import json

import pytest
from conftest import REQ, write_spec, to_work

from lair.core import GateError


def physical_spec(**kw):
    s = {"class": "physical", "tier": "basic", "goal": "shelf level",
         "acceptance": [{"id": "level", "evidence": "measurement", "quantity": "tilt", "unit": "mm/m",
                         "target": 0, "tolerance": 1},
                        {"id": "photo", "evidence": "file", "required_metadata": ["taken_at"]}]}
    s.update(kw)
    return s


def test_stages_cannot_be_skipped(fws):
    fws.intake("t1")
    with pytest.raises(GateError, match="next is abort or spec"):
        fws._append("t1", "verify", {}, by="agent-1")
    with pytest.raises(GateError, match="must be at 'spec'"):
        fws.prepare("t1")


def test_doer_comes_from_the_lease_not_a_flag(fws, folder, people, home):
    from lair.core import Workstation
    nolease = Workstation.open(folder, home, people.path)
    with pytest.raises(GateError, match="no lease"):
        nolease.intake("t1")
    forged = Workstation.open(folder, home, people.path, lease="made-up-token")
    with pytest.raises(GateError, match="does not cover"):
        forged.intake("t1")
    rec = fws.intake("t1")
    assert rec["data"]["doer"] == "agent-1" and rec["by"] == "agent-1"
    assert rec["data"]["request"].startswith("Add a function")  # the owner's queued text, not the agent's


def test_unregistered_project_refused(tmp_path, home, people):
    from lair.core import Workstation
    d = tmp_path / "other"; d.mkdir()
    with pytest.raises(GateError, match="not a registered project"):
        Workstation.open(d, home, people.path, lease="x").intake("t1")


def test_one_active_task(fws, folder, home, people):
    from conftest import enrol  # noqa
    fws.intake("t1")
    from lair.queue import Queue, owner_payload
    q = Queue(home, people.path)
    q.add("proj", "t2", "y", REQ, people.owner(owner_payload("add", project="proj", issue="t2", title="y",
                                                         request=REQ, priority=50, task="t2")), task="t2")
    assert q.claim("agent-2") is None  # one task at a time per project: the queue holds t2 back
    with pytest.raises(GateError, match="does not cover"):
        fws.intake("t2")


def test_non_git_folder_is_a_project(fws, folder):
    fws.intake("t1")
    write_spec(folder, physical_spec())
    to_work(fws)
    assert fws.stage("t1") == "prepare" and fws.root == folder.resolve()


@pytest.mark.parametrize("bad, msg", [
    ({"class": "rocket"}, "spec.class"),
    ({"tier": "gold"}, "spec.tier"),
    ({"acceptance": []}, "no acceptance"),
    ({"acceptance": [{"id": "x", "evidence": "measurement", "quantity": "q", "unit": "u", "target": 1}]}, "missing: tolerance"),
    ({"acceptance": [{"id": "x", "evidence": "file", "required_metadata": []}]}, "measurement"),
    ({"acceptance": [{"id": "x", "evidence": "vibes"}]}, "evidence' type"),
])
def test_spec_validation(fws, folder, bad, msg):
    fws.intake("t1")
    write_spec(folder, physical_spec(**bad))
    with pytest.raises(GateError, match=msg):
        fws.spec("t1")


def test_software_needs_a_command(ws, repo):
    ws.intake("t1")
    write_spec(repo, {"class": "software", "tier": "basic", "scope": {"paths": ["a"]},
                      "acceptance": [{"id": "ok", "evidence": "attestation", "role": "verifier",
                                      "statement": "fine", "why_not_deterministic": "x"}]})
    with pytest.raises(GateError, match="type command"):
        ws.spec("t1")


def test_attestation_must_say_why_not_deterministic(fws, folder):
    fws.intake("t1")
    spec = physical_spec()
    spec["acceptance"].append({"id": "a", "evidence": "attestation", "role": "inspector", "statement": "ok"})
    write_spec(folder, spec)
    with pytest.raises(GateError, match="why_not_deterministic"):
        fws.spec("t1")


def test_tampered_record_breaks_chain(fws, folder):
    import sqlite3
    fws.intake("t1")
    db = sqlite3.connect(fws.store.db_path)
    env = json.loads(db.execute("SELECT envelope FROM records").fetchone()[0])
    import base64
    st = json.loads(base64.b64decode(env["payload"]))
    st["predicate"]["data"]["doer"] = "someone-else"
    env["payload"] = base64.b64encode(json.dumps(st).encode()).decode()
    db.execute("UPDATE records SET envelope=?", (json.dumps(env),)); db.commit(); db.close()
    with pytest.raises(GateError, match="not written by the lair service"):
        fws.stage("t1")


def test_resigned_with_another_key_rejected(fws, folder, people):
    """An agent that rewrites a record and signs it with its own key is caught by the roster's service key."""
    import sqlite3
    from lair import dsse
    from lair.core_util import canonical, sha256
    fws.intake("t1")
    db = sqlite3.connect(fws.store.db_path)
    env = json.loads(db.execute("SELECT envelope FROM records").fetchone()[0])
    import base64
    body = json.loads(base64.b64decode(env["payload"]))["predicate"]
    body["data"]["doer"] = "someone-else"
    forged = dsse.sign(people.keys["agent-1"], dsse.statement("x", sha256(canonical(body)), "t", body))
    db.execute("UPDATE records SET envelope=?", (json.dumps(forged),)); db.commit(); db.close()
    with pytest.raises(GateError, match="not signed by the lair service key"):
        fws.stage("t1")


def test_store_key_must_match_roster(fws, people):
    people.data["service"]["public_key"] = people.data["verifiers"]["asha"]["public_key"]
    people.save()
    with pytest.raises(GateError, match="not the one in the owner's roster"):
        fws.intake("t1")


def test_hybrid_needs_class_per_criterion(fws, folder):
    fws.intake("t1")
    write_spec(folder, physical_spec(**{"class": "hybrid"}))
    with pytest.raises(GateError, match="class of every criterion"):
        fws.spec("t1")


def test_tier_floor_from_queue_and_policy(folder, home, people):
    from conftest import _ws, enrol
    _, lease = enrol(people, home, folder, "proj", tier="standard")
    fws = _ws(folder, home, people, lease)
    fws.intake("t1")
    write_spec(folder, physical_spec())
    with pytest.raises(GateError, match="below this project's floor 'standard'"):
        fws.spec("t1")
    people.data["policy"] = {"physical": {"min_tier": "full"}}; people.save()
    write_spec(folder, physical_spec(tier="standard"))
    with pytest.raises(GateError, match="floor 'full'"):
        fws.spec("t1")


def test_owner_policy_limits(fws, folder, people):
    people.data["policy"] = {"physical": {"max_tolerance": {"tilt": 0.5}, "min_criteria": 2, "roles": ["inspector"]}}
    people.save()
    fws.intake("t1")
    spec = physical_spec()
    spec["acceptance"][0]["independent_reading"] = False
    spec["acceptance"][0]["reader_role"] = "friend"
    write_spec(folder, spec)
    with pytest.raises(GateError) as e:
        fws.spec("t1")
    msg = str(e.value)
    assert "looser than the owner's limit 0.5" in msg and "independent_reading: false" in msg and "'friend'" in msg


def test_standard_spec_needs_non_doer_approval(folder, home, people):
    from conftest import _ws, enrol
    _, lease = enrol(people, home, folder, "proj", tier="standard")
    fws = _ws(folder, home, people, lease)
    fws.intake("t1")
    write_spec(folder, physical_spec(tier="standard"))
    fws.spec("t1")
    with pytest.raises(GateError, match="approved by someone other than the doer"):
        fws.prepare("t1")
    people.approve(fws, "t1", "spec", "ravi")  # ravi lacks spec-approver
    with pytest.raises(GateError, match="spec-approver"):
        fws.prepare("t1")
    people.approve(fws, "t1", "spec", "asha")
    rec = fws.prepare("t1")
    assert rec["data"]["spec_approvals"][0]["signer"] == "asha"


def test_rework_and_abort(fws, folder, people, tmp_path):
    fws.intake("t1")
    with pytest.raises(GateError, match="must be at 'verify'"):
        fws.rework("t1", "this needs a different bracket entirely")
    with pytest.raises(GateError, match="reason"):
        fws.abort("t1", "nope")
    fws.abort("t1", "the client cancelled the shelf project today")
    assert fws.active() is None and fws.queue().item("t1")["state"] == "aborted"
    with pytest.raises(GateError, match="cannot enter"):
        fws._append("t1", "spec", {}, by="agent-1")


def test_submission_type_must_match(fws, folder):
    fws.intake("t1")
    write_spec(folder, physical_spec())
    to_work(fws)
    with pytest.raises(GateError, match="takes 'measurement'"):
        fws.submit("t1", {"criterion": "level", "evidence": "file"})
