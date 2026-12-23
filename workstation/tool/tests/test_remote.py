"""Remote clients over HTTPS: tokens, roles, mTLS, loopback-only plain HTTP, and the signed roster."""
import json
import socket
import subprocess
import threading

import pytest
from conftest import sh
from tlsutil import make_pki

from lair import roster as ro
from lair import service, tokens
from lair.core_util import GateError
from lair.queue import owner_payload
from lair.store import Store


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def pki(tmp_path):
    return make_pki(tmp_path / "pki")


def start(home, roster, cfg, scheme="https"):
    url = f"{scheme}://127.0.0.1:{port()}"
    ready, stop = threading.Event(), threading.Event()
    t = threading.Thread(target=service.serve, args=(url, home, roster, ready, stop, cfg), daemon=True)
    t.start()
    assert ready.wait(5)
    return url, stop


@pytest.fixture
def https(home, people, pki):
    url, stop = start(home, people.path, {"tls": {"cert": pki["cert"], "key": pki["key"]}})
    yield url
    stop.set()


def test_token_required_and_roles_enforced(https, home, people, pki):
    st = Store(home)
    agent = tokens.issue(st, "agent-1", "agent")["token"]
    owner = tokens.issue(st, "melbin", "owner")["token"]
    ver = tokens.issue(st, "asha", "verifier")["token"]
    c = lambda tok: {"ca": pki["ca"], "token": tok}
    with pytest.raises(GateError, match="authentication required"):
        service.call_http(https, "service_key", {}, c(None))
    with pytest.raises(GateError, match="unknown"):
        service.call_http(https, "service_key", {}, c("lair_forged"))
    assert service.call_http(https, "service_key", {}, c(agent))["public_key"] == st.public_key()
    reg = dict(name="hall", path="service:hall", tier="standard", cls="physical")
    with pytest.raises(GateError, match="may not call queue_register"):
        service.call_http(https, "queue_register", dict(reg, approval=people.owner(owner_payload("register", **reg))), c(agent))
    service.call_http(https, "queue_register", dict(reg, approval=people.owner(owner_payload("register", **reg))), c(owner))
    with pytest.raises(GateError, match="only as itself"):
        service.call_http(https, "claim", {"agent": "agent-2"}, c(agent))
    with pytest.raises(GateError, match="may not call claim"):
        service.call_http(https, "claim", {"agent": "asha"}, c(ver))
    with pytest.raises(GateError, match="its own signatures"):
        service.call_http(https, "approve", {"project": "hall", "signer": "reviewer-bot", "kind": "signoff",
                                             "at": "x", "signature": "x"}, c(ver))
    tokens.revoke(st, "agent-1")
    with pytest.raises(GateError, match="revoked"):
        service.call_http(https, "service_key", {}, c(agent))


def test_tls_verified_by_the_client(https, home, tmp_path):
    tok = tokens.issue(Store(home), "agent-1", "agent")["token"]
    with pytest.raises(GateError, match="not reachable"):  # no CA given: the self-made CA is not trusted
        service.call_http(https, "service_key", {}, {"token": tok})


def test_mtls_requires_a_client_certificate(home, people, pki):
    url, stop = start(home, people.path, {"tls": {"cert": pki["cert"], "key": pki["key"], "client_ca": pki["ca"]}})
    tok = tokens.issue(Store(home), "agent-1", "agent")["token"]
    try:
        with pytest.raises(GateError):
            service.call_http(url, "service_key", {}, {"ca": pki["ca"], "token": tok})
        ok = service.call_http(url, "service_key", {}, {"ca": pki["ca"], "token": tok,
                                                        "client_cert": pki["client_cert"], "client_key": pki["client_key"]})
        assert ok["public_key"]
    finally:
        stop.set()


def test_plain_http_only_on_loopback(home, people):
    with pytest.raises(GateError, match="loopback only"):
        service.serve_http("http://0.0.0.0:8080", home, people.path, {})


def test_remote_caller_cannot_point_the_service_at_a_path(https, home, people, pki, folder):
    tok = tokens.issue(Store(home), "agent-1", "agent")["token"]
    with pytest.raises(GateError, match="name the project"):
        service.call_http(https, "status", {"root": str(folder)}, {"ca": pki["ca"], "token": tok})


# ---- the signed roster -------------------------------------------------------------------------
def test_roster_sync_accepts_only_the_owners_signature(tmp_path, people, home):
    src = tmp_path / "qg" / "roster"; src.mkdir(parents=True)
    f = src / "roster.json"; f.write_text(people.path.read_text())
    cfg = {"roster": {"source": str(tmp_path / "qg"), "owner_keys": [people.data["verifiers"]["melbin"]["public_key"]]}}
    with pytest.raises(FileNotFoundError):
        ro.sync(cfg, home)  # unsigned
    ro.sign(f, people.keys["asha"], "asha")
    with pytest.raises(GateError, match="not signed by a pinned owner key"):
        ro.sync(cfg, home)
    ro.sign(f, people.keys["melbin"], "melbin")
    out = ro.sync(cfg, home, Store(home))
    assert out["signed_by"] == "melbin" and (home / "roster.json").read_bytes() == f.read_bytes()
    d = json.loads(f.read_text()); d["verifiers"]["mallory"] = {"kind": "human", "roles": ["signoff"], "public_key": "x"}
    f.write_text(json.dumps(d))
    with pytest.raises(GateError, match="edited after signing"):
        ro.sync(cfg, home)


@pytest.mark.skipif(not __import__("shutil").which("git"), reason="git is only needed for a git roster source")
def test_roster_from_quality_gates_git_at_a_pinned_ref(tmp_path, people, home):
    qg = tmp_path / "quality-gates"; (qg / "roster").mkdir(parents=True)
    sh(qg, "git", "init", "-q", "-b", "main"); sh(qg, "git", "config", "user.email", "o@x"); sh(qg, "git", "config", "user.name", "o")
    f = qg / "roster" / "roster.json"; f.write_text(people.path.read_text())
    ro.sign(f, people.keys["melbin"], "melbin")
    sh(qg, "git", "add", "-A"); sh(qg, "git", "commit", "-qm", "roster"); sh(qg, "git", "tag", "roster-v1")
    cfg = {"roster": {"source": f"git+file://{qg}", "ref": "roster-v1",
                      "owner_keys": [people.data["verifiers"]["melbin"]["public_key"]]}}
    assert ro.sync(cfg, home)["origin"].startswith(f"file://{qg}@")
    with pytest.raises(GateError, match="pinned ref"):
        ro.sync({"roster": dict(cfg["roster"], ref=None)}, home)
