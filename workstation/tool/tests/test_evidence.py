import pytest
from conftest import AT, REQ, write_spec, to_work

from lair import evidence as ev
from lair.core import GateError

READ = {"value": 0.4, "unit": "mm/m", "instrument": "level-01", "read_at": AT}


def reading_sha(sub):
    return ev._sha(ev.canonical({k: sub[k] for k in ("value", "unit", "instrument", "read_at")}).encode())


def setup(fws, folder, crit):
    fws.intake("t1")
    write_spec(folder, {"class": "physical", "tier": "basic", "acceptance": [
        crit, {"id": "photo", "evidence": "file", "required_metadata": ["taken_at"]}]})
    to_work(fws)


def photo(fws, tmp_path, meta=None):
    p = tmp_path / "shelf.jpg"; p.write_bytes(b"\xff\xd8jpeg-bytes")
    fws.submit("t1", ev.make_submission("file", "photo", "agent-1", {"metadata": meta or {"taken_at": AT}},
                                        fws.blobs(), p))


LEVEL = {"id": "level", "evidence": "measurement", "quantity": "tilt", "unit": "mm/m", "target": 0, "tolerance": 1}


def submit_reading(fws, people, sub, signer="asha"):
    sub = dict(sub, criterion="level", evidence="measurement")
    if signer:
        sub["attestation"] = people.attest(signer, "t1", "level", "reading taken by me", reading_sha(sub))
    fws.submit("t1", sub)


def test_measurement_signed_by_inspector_passes(fws, folder, people, tmp_path):
    setup(fws, folder, LEVEL); photo(fws, tmp_path); submit_reading(fws, people, READ)
    assert fws.verify("t1")["stage"] == "verify"


@pytest.mark.parametrize("change, msg", [
    ({"value": 1.5}, "outside 0.0 \\+/- 1.0"),
    ({"unit": "deg"}, "unit deg"),
    ({"instrument": "scale-02"}, "calibration was due"),
    ({"instrument": "tape"}, "not in the roster"),
])
def test_measurement_failures(fws, folder, people, tmp_path, change, msg):
    setup(fws, folder, LEVEL); photo(fws, tmp_path); submit_reading(fws, people, dict(READ, **change))
    with pytest.raises(GateError, match=msg):
        fws.verify("t1")


def test_doer_cannot_take_independent_reading(fws, folder, people, tmp_path):
    setup(fws, folder, LEVEL); photo(fws, tmp_path); submit_reading(fws, people, READ, signer="agent-1")
    with pytest.raises(GateError, match="doer"):
        fws.verify("t1")


def test_unsigned_independent_reading(fws, folder, people, tmp_path):
    setup(fws, folder, LEVEL); photo(fws, tmp_path); submit_reading(fws, people, READ, signer=None)
    with pytest.raises(GateError, match="reader's signature"):
        fws.verify("t1")


def test_signature_over_other_value_fails(fws, folder, people, tmp_path):
    setup(fws, folder, LEVEL); photo(fws, tmp_path)
    sub = dict(READ, criterion="level", evidence="measurement")
    sub["attestation"] = people.attest("asha", "t1", "level", "reading taken by me", reading_sha(sub))
    sub["value"] = 0.9  # edited after signing
    fws.submit("t1", sub)
    with pytest.raises(GateError, match="does not verify"):
        fws.verify("t1")


def test_file_hash_and_metadata(fws, folder, people, tmp_path):
    people.data["policy"] = {"physical": {"allow_doer_reading": True}}; people.save()
    setup(fws, folder, dict(LEVEL, independent_reading=False))
    photo(fws, tmp_path, meta={"location": "hall"})
    fws.submit("t1", dict(READ, criterion="level", evidence="measurement"))
    with pytest.raises(GateError, match="metadata missing: taken_at"):
        fws.verify("t1")
    photo(fws, tmp_path)
    blob = next(fws.blobs().iterdir()); blob.write_bytes(b"swapped")
    with pytest.raises(GateError, match="hash changed"):
        fws.verify("t1")


@pytest.fixture
def bookings():
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"id":"B-17","status":"confirmed"}' if self.path == "/bookings/B-17" else b'{"status":"pending"}'
            self.send_response(200); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def record_spec(base):
    return {"class": "service", "tier": "basic", "acceptance": [
        {"id": "booked", "evidence": "record", "system": "bookings",
         "fetch": {"kind": "http", "url": base + "/bookings/{id}", "expect": "confirmed"},
         "ref_patterns": {"id": "^B-[0-9]{1,6}$"}},
        {"id": "paid", "evidence": "record", "system": "bank", "role": "client"},
        {"id": "ok", "evidence": "attestation", "role": "client", "statement": "Workshop delivered as briefed",
         "why_not_deterministic": "client satisfaction is a judgement"}]}


def test_record_fetch_and_attestation(fws, folder, people, tmp_path, bookings):
    fws.intake("t1")
    write_spec(folder, record_spec(bookings))
    to_work(fws)
    fws.submit("t1", {"criterion": "booked", "evidence": "record", "ref": {"id": "B-99"}})
    fws.submit("t1", {"criterion": "paid", "evidence": "record", "ref": {"txn": "T1"},
                      "attestation": people.attest("ravi", "t1", "paid", "paid", ev._sha(ev.canonical({"txn": "T1"}).encode()))})
    fws.submit("t1", {"criterion": "ok", "evidence": "attestation",
                      "attestation": people.attest("ravi", "t1", "ok", "Workshop delivered, roughly")})
    with pytest.raises(GateError) as e:
        fws.verify("t1")
    assert "does not show the expected state" in str(e.value) and "statement differs" in str(e.value)
    fws.submit("t1", {"criterion": "booked", "evidence": "record", "ref": {"id": "B-17"}})
    fws.submit("t1", {"criterion": "ok", "evidence": "attestation",
                      "attestation": people.attest("ravi", "t1", "ok", "Workshop delivered as briefed")})
    assert fws.verify("t1")["stage"] == "verify"


@pytest.mark.parametrize("ref", ["B-17; touch pwned", "$(touch pwned)", "../../etc/passwd", "B-17`id`"])
def test_record_ref_injection_refused(fws, folder, people, tmp_path, bookings, ref):
    fws.intake("t1")
    write_spec(folder, record_spec(bookings))
    to_work(fws)
    fws.submit("t1", {"criterion": "booked", "evidence": "record", "ref": {"id": ref}})
    with pytest.raises(GateError, match="does not match"):
        fws.verify("t1")
    assert not (folder / "pwned").exists()


@pytest.mark.parametrize("fetch, msg", [("grep {id} bookings.csv", "named fetcher"),
                                         ({"kind": "shell", "cmd": "x"}, "named fetcher"),
                                         ({"kind": "http", "url": "https://x/{id}"}, "ref_patterns")])
def test_record_fetch_must_be_named_and_patterned(fws, folder, fetch, msg):
    fws.intake("t1")
    write_spec(folder, {"class": "service", "tier": "basic", "acceptance": [
        {"id": "booked", "evidence": "record", "system": "bookings", "fetch": fetch}]})
    with pytest.raises(GateError, match=msg):
        fws.spec("t1")


@pytest.mark.parametrize("change, msg", [
    ({"instrument": "level-02", "value": 0.8}, "less the instrument uncertainty 0.3"),
    ({"instrument": "nocert"}, "no calibration certificate"),
    ({"read_at": "16/10/2026"}, "ISO date"),
    ({"read_at": "2099-01-01T00:00:00"}, "in the future"),
])
def test_calibration_traceability_and_guard_band(fws, folder, people, tmp_path, change, msg):
    setup(fws, folder, LEVEL); photo(fws, tmp_path); submit_reading(fws, people, dict(READ, **change))
    with pytest.raises(GateError, match=msg):
        fws.verify("t1")


def test_guard_band_accepts_inside(fws, folder, people, tmp_path):
    setup(fws, folder, LEVEL); photo(fws, tmp_path)
    submit_reading(fws, people, dict(READ, instrument="level-02", value=0.6))
    res = fws.verify("t1")["data"]["pack"]["results"]
    assert res[0]["uncertainty"] == 0.3 and res[0]["certificate"] == "CAL-882"


def test_uncertainty_not_smaller_than_tolerance(fws, folder, people, tmp_path):
    setup(fws, folder, dict(LEVEL, tolerance=0.3)); photo(fws, tmp_path)
    submit_reading(fws, people, dict(READ, instrument="level-02", value=0.0))
    with pytest.raises(GateError, match="not smaller than the tolerance"):
        fws.verify("t1")


def test_wrong_role(fws, folder, people, tmp_path):
    setup(fws, folder, dict(LEVEL, reader_role="inspector")); photo(fws, tmp_path)
    submit_reading(fws, people, READ, signer="ravi")
    with pytest.raises(GateError, match="does not hold role 'inspector'"):
        fws.verify("t1")
