"""Service-owned state: DSSE signing, verify-pack anywhere, the off-box anchor, fixed machine paths."""
import base64
import copy
import json
import sqlite3
import subprocess

import pytest
from conftest import AT, REQ, sh, write_spec, to_work

from lair import dsse, paths
from lair import evidence as ev
from lair.anchor import anchor, check
from lair.core import GateError, approval_payload
from lair.pack import verify_pack


def signed_task(fws, folder, people, tmp_path, tier="basic"):
    fws.intake("t1")
    write_spec(folder, {"class": "service", "tier": tier, "acceptance": [
        {"id": "doc", "evidence": "document", "approver_role": "client"}]})
    to_work(fws)
    p = tmp_path / "r.pdf"; p.write_bytes(b"%PDF")
    sub = ev.make_submission("document", "doc", "agent-1", {}, fws.blobs(), p)
    sub["attestation"] = people.attest("ravi", "t1", "doc", "approved", sub["sha256"])
    fws.submit("t1", sub); fws.verify("t1")
    people.signoff(fws, "t1", "reviewer-bot"); fws.signoff("t1")
    return json.loads((folder / ".lair/tasks/t1/chain.json").read_text())


def test_envelope_is_dsse_with_in_toto_statement(fws):
    fws.intake("t1")
    env = fws.store.envelopes(fws.key(), "t1")[0]
    st = json.loads(base64.b64decode(env["payload"]))
    assert env["payloadType"] == "application/vnd.in-toto+json"
    assert st["_type"] == "https://in-toto.io/Statement/v1" and st["predicateType"] == "https://lair.dev/record/v1"
    assert dsse.pae("t", b"ab") == b"DSSEv1 1 t 2 ab"


def test_verify_pack_accepts_a_good_chain(fws, folder, people, tmp_path):
    chain = signed_task(fws, folder, people, tmp_path)
    assert verify_pack(chain, ev.Roster.load(people.path))[0] == []


def test_verify_pack_rejects_a_forged_signoff(fws, folder, people, tmp_path):
    chain = signed_task(fws, folder, people, tmp_path)
    roster = ev.Roster.load(people.path)
    # rebuild the sign-off record with a forged signature, re-signed by a key that is not the service's
    bad = copy.deepcopy(chain)
    st = json.loads(base64.b64decode(bad["envelopes"][-1]["payload"]))
    st["predicate"]["data"]["signoffs"][0]["signature"] = base64.b64encode(b"x" * 64).decode()
    bad["envelopes"][-1] = dsse.sign(people.keys["agent-1"], st)
    assert any("not signed by the lair service" in p for p in verify_pack(bad, roster)[0])


def test_verify_pack_rechecks_signatures_inside_a_validly_signed_chain(fws, folder, people, tmp_path, home):
    """Even with the service key (a compromised service), a forged sign-off fails against the roster."""
    from lair.store import Store
    chain = signed_task(fws, folder, people, tmp_path)
    priv = Store(home).private_key()
    bad = copy.deepcopy(chain)
    st = json.loads(base64.b64decode(bad["envelopes"][-1]["payload"]))
    pred = st["predicate"]
    pred["data"]["signoffs"][0]["signature"] = ev.sign(people.keys["agent-1"], approval_payload(
        "signoff", "t1", pred["data"]["pack_sha256"], "reviewer-bot", AT))
    from lair.core_util import canonical, sha256
    st["subject"][0]["digest"]["sha256"] = sha256(canonical(pred))
    bad["envelopes"][-1] = dsse.sign(priv, st)
    assert any("sign-off by reviewer-bot" in p for p in verify_pack(bad, ev.Roster.load(people.path))[0])


def test_verify_pack_rechecks_attestations(fws, folder, people, tmp_path, home):
    from lair.core_util import canonical, sha256
    from lair.store import Store
    chain = signed_task(fws, folder, people, tmp_path)
    priv = Store(home).private_key()
    bad = copy.deepcopy(chain)
    envs = bad["envelopes"]
    vi = next(i for i, e in enumerate(envs) if json.loads(base64.b64decode(e["payload"]))["predicate"]["stage"] == "verify")
    st = json.loads(base64.b64decode(envs[vi]["payload"]))
    st["predicate"]["data"]["pack"]["submissions"]["doc"]["attestation"]["statement"] = "changed"
    assert any("evidence doc" in p or "pack hash" in p or "broken" in p
               for p in verify_pack(dict(bad, envelopes=envs[:vi] + [dsse.sign(priv, st)] + envs[vi + 1:]),
                                    ev.Roster.load(people.path))[0])


def test_verify_pack_needs_spec_approval_for_standard(folder, home, people, tmp_path):
    from conftest import _ws, enrol
    _, lease = enrol(people, home, folder, "proj", tier="standard")
    fws = _ws(folder, home, people, lease)
    chain = signed_task(fws, folder, people, tmp_path, tier="standard")
    assert verify_pack(chain, ev.Roster.load(people.path))[0] == []
    people.data["verifiers"]["asha"]["roles"].remove("spec-approver"); people.save()
    assert any("spec approval" in p for p in verify_pack(chain, ev.Roster.load(people.path))[0])


def test_verify_pack_without_service_key_in_roster(fws, folder, people, tmp_path):
    chain = signed_task(fws, folder, people, tmp_path)
    people.data.pop("service"); people.save()
    assert verify_pack(chain, ev.Roster.load(people.path))[0] == ["the roster names no lair service public key"]


@pytest.fixture
def remote(tmp_path):
    r = tmp_path / "anchors.git"
    subprocess.run(["git", "init", "-q", "--bare", str(r)], check=True)
    return str(r)


def test_anchor_detects_a_rewritten_chain(fws, folder, people, tmp_path, remote):
    fws.intake("t1")
    assert anchor(fws.store, remote)["tasks"] == 1
    assert check(fws.store, remote, fws.store.public_key()) == []
    tags = subprocess.run(["git", "--git-dir", remote, "tag"], capture_output=True, text=True).stdout
    assert tags.startswith("lair-anchor-")
    # a full rewrite: delete the task and re-create it (even correctly signed, the anchored hash is gone)
    db = sqlite3.connect(fws.store.db_path); db.execute("DELETE FROM records"); db.commit(); db.close()
    assert any("no longer in the chain" in f for f in check(fws.store, remote, fws.store.public_key()))


def test_anchor_extends_cleanly(fws, folder, people, remote):
    fws.intake("t1")
    anchor(fws.store, remote)
    write_spec(folder, {"class": "service", "tier": "basic", "acceptance": [
        {"id": "doc", "evidence": "document", "approver_role": "client"}]})
    fws.spec("t1")
    assert check(fws.store, remote, fws.store.public_key()) == []  # later records extend the anchored head
    anchor(fws.store, remote)
    assert check(fws.store, remote, fws.store.public_key()) == []


def test_paths_ignore_environment_unless_dev(monkeypatch, tmp_path):
    monkeypatch.delenv("LAIR_DEV", raising=False)
    monkeypatch.setenv("LAIR_ROSTER", str(tmp_path / "agent-written-roster.json"))
    monkeypatch.setenv("LAIR_HOME", str(tmp_path))
    assert paths.roster() != tmp_path / "agent-written-roster.json"
    assert paths.home() != tmp_path
    monkeypatch.setenv("LAIR_DEV", "1")
    assert paths.roster() == tmp_path / "agent-written-roster.json"


def test_dev_store_is_not_accepted_by_the_owners_roster(fws, folder, people, tmp_path):
    """A dev-mode run signs with its own key; verify-pack against the real roster refuses it."""
    from lair.core import Workstation
    from lair.store import Store
    chain = signed_task(fws, folder, people, tmp_path)
    other = Store(tmp_path / "dev-home").public_key()
    people.data["service"]["public_key"] = other; people.save()
    assert any("not signed by the lair service key" in p for p in verify_pack(chain, ev.Roster.load(people.path))[0])
