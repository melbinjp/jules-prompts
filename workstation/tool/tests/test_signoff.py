import pytest
from conftest import AT, REQ, write_spec, to_work

from lair import evidence as ev
from lair.core import GateError, Workstation


def verified(fws, folder, tier):
    fws.intake("t1")
    write_spec(folder, {"class": "service", "tier": tier, "acceptance": [
        {"id": "doc", "evidence": "document", "approver_role": "client"}]})
    to_work(fws)


def approve(fws, people, tmp_path):
    p = tmp_path / "report.pdf"; p.write_bytes(b"%PDF report")
    sub = ev.make_submission("document", "doc", "agent-1", {}, fws.blobs(), p)
    sub["attestation"] = people.attest("ravi", "t1", "doc", "approved", sub["sha256"])
    fws.submit("t1", sub)
    fws.verify("t1")


def test_doer_cannot_sign_off(fws, folder, people, tmp_path):
    verified(fws, folder, "basic"); approve(fws, people, tmp_path)
    people.signoff(fws, "t1", "agent-1")
    with pytest.raises(GateError, match="doer cannot approve"):
        fws.signoff("t1")
    people.signoff(fws, "t1", "reviewer-bot")
    assert fws.signoff("t1")["data"]["signers"] == ["reviewer-bot"]
    assert fws.done("t1")["stage"] == "done" and fws.active() is None


def test_full_tier_needs_two_and_a_human(fws, folder, people, tmp_path):
    verified(fws, folder, "full"); approve(fws, people, tmp_path)
    people.signoff(fws, "t1", "reviewer-bot")
    with pytest.raises(GateError, match="needs 2"):
        fws.signoff("t1")
    # a second agent-kind signer would still lack a human; use a forged human signature first
    fws.add_signoff("t1", "asha", AT, ev.sign(people.keys["reviewer-bot"],
                    Workstation.signoff_payload("t1", fws.verify_chain("t1")[-1]["data"]["pack_sha256"], "asha", AT)))
    with pytest.raises(GateError, match="asha: signature by asha does not verify"):
        fws.signoff("t1")
    people.signoff(fws, "t1", "asha")
    assert sorted(fws.signoff("t1")["data"]["signers"]) == ["asha", "reviewer-bot"]


def test_signoff_of_other_pack_rejected(fws, folder, people, tmp_path):
    verified(fws, folder, "basic"); approve(fws, people, tmp_path)
    people.signoff(fws, "t1", "reviewer-bot", pack_sha="0" * 64)
    with pytest.raises(GateError, match="does not verify"):
        fws.signoff("t1")


def test_done_requires_signoff(fws, folder, people, tmp_path):
    verified(fws, folder, "basic"); approve(fws, people, tmp_path)
    with pytest.raises(GateError, match="must be at 'signoff'"):
        fws.done("t1")


def test_attester_cannot_also_sign_off(fws, folder, people, tmp_path):
    verified(fws, folder, "basic"); approve(fws, people, tmp_path)  # ravi approved the document
    people.signoff(fws, "t1", "ravi")
    with pytest.raises(GateError, match="four eyes"):
        fws.signoff("t1")


def test_signed_rejection_sends_to_rework(fws, folder, people, tmp_path):
    verified(fws, folder, "basic"); approve(fws, people, tmp_path)
    with pytest.raises(GateError, match="not accepted"):
        fws.reject("t1", "asha", AT, "the bracket is the wrong colour", "bogus")
    rec = people.reject(fws, "t1", "asha", "the report omits the attendance figures")
    assert rec["stage"] == "rework" and rec["data"]["rejected_by"] == "asha"
    with pytest.raises(GateError, match="must be at 'verify'"):  # the pack must be verified again
        people.signoff(fws, "t1", "reviewer-bot")
    fws.verify("t1")
    assert fws.stage("t1") == "verify"
    from lair.queue import Queue
    rep = Queue(fws.home, fws.roster_path).report()
    assert rep["items"][0]["reworks"] == 1 and rep["projects"]["proj"]["rework_rate"] == 1.0
