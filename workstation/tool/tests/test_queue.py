import sqlite3
import threading
import time

import pytest
from conftest import REQ, enrol, sh, sw_commit_fix, sw_to_work

from lair.core_util import GateError
from lair.queue import Queue, owner_payload, render_markdown
from lair.watchdog import scan_local


def add(q, people, project, issue, prio=50):
    return q.add(project, issue, issue, REQ, people.owner(owner_payload(
        "add", project=project, issue=issue, title=issue, request=REQ, priority=prio)), prio)


def reg(q, people, name, path, tier="basic", cls="hybrid"):
    q.register(name, str(path), tier, cls, people.owner(owner_payload("register", name=name, path=str(path),
                                                                      tier=tier, cls=cls)))


@pytest.fixture
def q(home, people, tmp_path):
    qu = Queue(home, people.path)
    for n in ("a", "b", "c"):
        (tmp_path / n).mkdir()
        reg(qu, people, n, tmp_path / n)
    return qu


def test_queue_changes_need_the_owner(q, people, tmp_path):
    with pytest.raises(GateError, match="owner's signature"):
        q.register("x", str(tmp_path), "basic", "service", None)
    forged = {"signer": "asha", "signature": people.owner(owner_payload("add"))["signature"]}
    with pytest.raises(GateError, match="'owner' role"):
        q.add("a", "1", "t", REQ, forged)
    lowered = people.owner(owner_payload("register", name="a", path=str(tmp_path / "a"), tier="full", cls="hybrid"))
    with pytest.raises(GateError, match="does not verify"):  # signed for full, replayed for basic
        q.register("a", str(tmp_path / "a"), "basic", "hybrid", lowered)


def test_unregistered_refused(q, people):
    with pytest.raises(GateError, match="not registered"):
        add(q, people, "nope", "1")


def test_claim_needs_a_roster_agent_not_a_verifier(q, people):
    add(q, people, "a", "1")
    with pytest.raises(GateError, match="not an agent"):
        q.claim("someone")
    people.data["agents"]["asha"] = {}; people.save()
    with pytest.raises(GateError, match="cannot also be a doer"):
        q.claim("asha")


def test_one_per_project_priority_and_token(q, people):
    add(q, people, "a", "1", 10); add(q, people, "a", "2", 90); add(q, people, "b", "3", 50)
    first = q.claim("agent-1")
    assert first["task"] == "a-2" and len(first["lease"]) > 30
    assert q.claim("agent-2")["task"] == "b-3"
    assert q.claim("agent-1") is None  # a is busy
    db = sqlite3.connect(q.store.db_path)
    assert first["lease"] not in str(db.execute("SELECT * FROM items").fetchall())  # only its hash is stored


def test_concurrent_claims_do_not_double_lease(q, people):
    add(q, people, "a", "1")
    got = []
    ts = [threading.Thread(target=lambda: got.append(q.claim("agent-1"))) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len([g for g in got if g]) == 1


def test_lease_enforced_heartbeat_and_expiry(q, people):
    add(q, people, "a", "1")
    lease = q.claim("agent-1")["lease"]
    now = time.time()
    assert q.check_lease(lease, "a-1", "a", now) == "agent-1"
    with pytest.raises(GateError, match="does not cover"):
        q.check_lease(lease, "a-9", "a", now)
    q.heartbeat(lease, now + 3 * 3600)
    assert q.check_lease(lease, "a-1", "a", now + 6 * 3600) == "agent-1"
    with pytest.raises(GateError, match="expired"):
        q.check_lease(lease, "a-1", "a", now + 9 * 3600)
    for n in range(3):
        q.report(now=now + (n + 3) * 9 * 3600)
        if n < 2:
            assert q.claim("agent-2", now=now + (n + 3) * 9 * 3600)
    assert q.item("a-1")["state"] == "needs-owner"
    assert set(q.item("a-1")["doers"]) == {"agent-1", "agent-2"}


def test_expired_lease_blocks_transitions(ws, repo, monkeypatch):
    import lair.queue as qm
    ws.intake("t1")
    monkeypatch.setattr(qm.time, "time", lambda: 10 ** 12)
    with pytest.raises(GateError, match="expired"):
        ws.spec("t1")


def test_states_follow_the_chain_not_the_agent(ws, repo, people):
    q = ws.queue()
    sw_to_work(ws, repo)
    assert q.report()["items"][0]["state"] == "claimed"
    sw_commit_fix(repo); ws.verify("t1")
    assert q.report()["items"][0]["state"] == "awaiting-signoff"
    people.signoff(ws, "t1", "reviewer-bot"); ws.signoff("t1")
    sh(repo, "git", "add", "-A"); sh(repo, "git", "commit", "-qm", "ev")
    ws.done("t1")
    rep = q.report()
    assert rep["items"][0]["state"] == "done" and rep["projects"]["repo"]["done"] == 1
    assert "| repo | software | basic |" in render_markdown(rep)


def test_local_watchdog(ws, repo, people):
    q = ws.queue()
    sw_to_work(ws, repo)
    assert scan_local(q) == []
    assert any("for 9 days" in f for f in scan_local(q, now=time.time() + 9 * 86400))
    people.data["verifiers"]["asha"]["roles"].append("extra"); people.save()
    assert any("roster changed" in f for f in scan_local(q))
    db = sqlite3.connect(q.store.db_path)
    db.execute("DELETE FROM records WHERE seq=0"); db.commit(); db.close()
    assert any("broken" in x or "cannot follow" in x for x in scan_local(q))
