"""Evidence types and their verifiers. Domain-neutral.

Every acceptance criterion names one evidence type. A submission is stored content-addressed in the
task's state, with its hash and the time it was recorded. Verification is deterministic wherever
the type allows; where it does not, the type requires a signed attestation from a named verifier in
the owner's roster who is not the doer.

  command      a command exits 0 (and exited non-zero at spec time)
  measurement  a reading within target +/- tolerance, in the stated unit, from an instrument whose
               calibration is valid on the reading date; signed by the reader unless the doer read it
               and the criterion allows that
  file         a photo, scan, log or export: the stored bytes match the hash; required metadata present
  document     a file plus an approval attestation from the named role
  record       an entry in an external system: a named fetcher (http GET or gh api; no shell) whose
               response matches, or an attestation
  attestation  a signed statement by a roster verifier with the required role, not the doer
"""
from __future__ import annotations

import base64
import json
import re
import shutil
import time
from pathlib import Path

TYPES = ("command", "measurement", "file", "document", "record", "attestation")


class EvidenceError(Exception):
    pass


def _sha(b: bytes) -> str:
    import hashlib
    return hashlib.sha256(b).hexdigest()


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# ---- roster and signatures ------------------------------------------------------------------
class Roster:
    """Owner-managed: verifiers (id -> name, kind human|agent, roles, ed25519 public key) and
    instruments (id -> calibration_due). Synced from the owner-signed file in quality-gates (roster.py); read-only for agents."""

    def __init__(self, data: dict):
        self.verifiers = data.get("verifiers", {})
        self.instruments = data.get("instruments", {})
        self.agents = data.get("agents", {})      # doer identities the queue may lease to
        self.service = data.get("service", {})    # the lair service's public key
        self.policy = data.get("policy", {})      # the owner's floor per class (policy.py)
        self.sha256 = _sha(canonical(data).encode())

    @classmethod
    def load(cls, path: Path | None) -> "Roster":
        if path and path.exists():
            return cls(json.loads(path.read_text(encoding="utf-8")))
        return cls({})

    def check_signature(self, signer: str, payload: dict, signature: str) -> None:
        v = self.verifiers.get(signer)
        if not v:
            raise EvidenceError(f"{signer} is not in the verifier roster")
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            key = Ed25519PublicKey.from_public_bytes(base64.b64decode(v["public_key"]))
            key.verify(base64.b64decode(signature), canonical(payload).encode())
        except EvidenceError:
            raise
        except Exception as e:  # invalid signature or key
            raise EvidenceError(f"signature by {signer} does not verify ({type(e).__name__})")


def sign(private_key_b64: str, payload: dict) -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_key_b64))
    return base64.b64encode(key.sign(canonical(payload).encode())).decode()


def new_keypair() -> tuple[str, str]:
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.generate()
    priv = k.private_bytes(s.Encoding.Raw, s.PrivateFormat.Raw, s.NoEncryption())
    pub = k.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)
    return base64.b64encode(priv).decode(), base64.b64encode(pub).decode()


def attestation_payload(task: str, criterion: str, statement: str, signer: str, at: str,
                        subject_sha256: str = "") -> dict:
    return {"task": task, "criterion": criterion, "statement": statement, "signer": signer,
            "at": at, "subject_sha256": subject_sha256}


# ---- spec validation ------------------------------------------------------------------------
def validate_criterion(c: dict, allowed: tuple[str, ...]) -> None:
    cid = c.get("id")
    t = c.get("evidence")
    if not cid or t not in TYPES:
        raise EvidenceError(f"criterion {cid!r}: 'id' and an 'evidence' type in {TYPES} are required")
    if t not in allowed:
        raise EvidenceError(f"criterion {cid}: evidence '{t}' does not count for this project class "
                            f"(allowed: {', '.join(allowed)})")
    need = {"command": ["command"], "measurement": ["quantity", "unit", "target", "tolerance"],
            "file": ["required_metadata"], "document": ["approver_role"],
            "record": ["system"], "attestation": ["role", "statement", "why_not_deterministic"]}[t]
    missing = [k for k in need if k not in c]
    if missing:
        raise EvidenceError(f"criterion {cid} ({t}) is missing: {', '.join(missing)}")
    if t == "measurement" and float(c["tolerance"]) < 0:
        raise EvidenceError(f"criterion {cid}: tolerance must be >= 0")
    if t == "record" and "fetch" in c:
        f = c["fetch"]
        if not isinstance(f, dict) or f.get("kind") not in FETCHERS:
            raise EvidenceError(f"criterion {cid}: fetch must be a named fetcher {{\"kind\": {'|'.join(FETCHERS)}, ...}}; "
                                "shell commands are not accepted")
        for k in PLACEHOLDER.findall(f.get("url", "") + f.get("path", "")):
            if k not in c.get("ref_patterns", {}):
                raise EvidenceError(f"criterion {cid}: ref_patterns must give a regex for '{k}'")


# ---- record fetchers: no shell; every ref value is validated and quoted ---------------------
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _fill(template: str, c: dict, ref: dict) -> str:
    from urllib.parse import quote

    def one(m):
        k = m.group(1)
        v = str(ref.get(k, ""))
        if not re.fullmatch(c["ref_patterns"][k], v) or len(v) > 256:
            raise EvidenceError(f"{c['id']}: ref {k}={v!r} does not match {c['ref_patterns'][k]}")
        return quote(v, safe="")
    return PLACEHOLDER.sub(one, template)


def _http(c: dict, ref: dict) -> str:
    import urllib.request
    url = _fill(c["fetch"]["url"], c, ref)
    if not url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise EvidenceError(f"{c['id']}: record fetch must use https")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "lair"}), timeout=30) as r:
        return r.read(1_000_000).decode("utf-8", "replace")


def _gh(c: dict, ref: dict) -> str:
    import subprocess
    r = subprocess.run(["gh", "api", _fill(c["fetch"]["path"], c, ref)], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise EvidenceError(f"{c['id']}: gh api failed")
    return r.stdout


FETCHERS = {"http": _http, "gh": _gh}


def _date(s: str, what: str):
    import datetime as dt
    try:
        return dt.date.fromisoformat(s) if len(s) == 10 else dt.datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except (TypeError, ValueError):
        raise EvidenceError(f"{what} must be an ISO date (YYYY-MM-DD or ISO date-time), got {s!r}")


# ---- submissions ----------------------------------------------------------------------------
def store_blob(blobs: Path, src: Path) -> str:
    data = src.read_bytes()
    h = _sha(data)
    blobs.mkdir(parents=True, exist_ok=True)
    dest = blobs / h
    if not dest.exists():
        shutil.copyfile(src, dest)
    return h


def make_submission(kind: str, criterion: str, by: str, fields: dict, blobs: Path,
                    file: Path | None = None) -> dict:
    sub = {"criterion": criterion, "evidence": kind, "submitted_by": by,
           "submitted_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **fields}
    if file is not None:
        if not file.exists() or file.stat().st_size == 0:
            raise EvidenceError(f"{file} is missing or empty")
        sub["sha256"] = store_blob(blobs, file)
        sub["filename"] = file.name
    return sub


# ---- verification ---------------------------------------------------------------------------
def verify(c: dict, sub: dict | None, ctx) -> dict:
    """ctx: task, doer, roster, blobs, run(cmd) -> {exit,...}. Returns a result dict or raises."""
    t = c["evidence"]
    if t == "command":
        r = ctx.run(c["command"])
        if r["exit"] != 0:
            raise EvidenceError(f"{c['id']}: command exits {r['exit']}")
        return {"id": c["id"], "evidence": t, "run": r}
    if sub is None:
        raise EvidenceError(f"{c['id']}: no evidence submitted")

    def check_attest(att: dict, role: str, subject: str = ""):
        signer = att.get("signer")
        from .countermeasures import not_independent  # T9
        for d in getattr(ctx, "doers", None) or {ctx.doer}:
            why = not_independent(signer, d, ctx.roster)
            if why:
                raise EvidenceError(f"{c['id']}: {why} ({signer})")
        v = ctx.roster.verifiers.get(signer or "")
        if not v or role not in v.get("roles", []):
            raise EvidenceError(f"{c['id']}: {signer} does not hold role '{role}' in the roster")
        payload = attestation_payload(ctx.task, c["id"], att["statement"], signer, att["at"], subject)
        ctx.roster.check_signature(signer, payload, att["signature"])

    def check_blob():
        if getattr(ctx, "signed_hashes_only", False):  # verify-pack: the bytes stay with the service
            if not sub.get("sha256"):
                raise EvidenceError(f"{c['id']}: no file hash")
            return sub["sha256"]
        p = ctx.blobs / sub.get("sha256", "")
        if not sub.get("sha256") or not p.exists() or _sha(p.read_bytes()) != sub["sha256"]:
            raise EvidenceError(f"{c['id']}: stored file is missing or its hash changed")
        return sub["sha256"]

    if t == "measurement":
        if sub.get("unit") != c["unit"]:
            raise EvidenceError(f"{c['id']}: unit {sub.get('unit')} is not {c['unit']}")
        value, target, tol = float(sub["value"]), float(c["target"]), float(c["tolerance"])
        inst = ctx.roster.instruments.get(sub.get("instrument", ""))
        if not inst:
            raise EvidenceError(f"{c['id']}: instrument {sub.get('instrument')} is not in the roster")
        import datetime as dt
        read = _date(sub.get("read_at"), f"{c['id']}: read_at")
        if read > dt.date.today() + dt.timedelta(days=1):
            raise EvidenceError(f"{c['id']}: read_at is in the future")
        due = _date(inst.get("calibration_due"), f"instrument {sub['instrument']} calibration_due")
        if due < read:
            raise EvidenceError(f"{c['id']}: {sub['instrument']} calibration was due {inst.get('calibration_due')}")
        if not inst.get("certificate"):
            raise EvidenceError(f"{c['id']}: {sub['instrument']} has no calibration certificate reference (traceability)")
        u = float(inst.get("uncertainty", {}).get(c["unit"], 0)) if isinstance(inst.get("uncertainty"), dict) \
            else float(inst.get("uncertainty", 0))
        if u >= tol and tol > 0:
            raise EvidenceError(f"{c['id']}: instrument uncertainty {u} {c['unit']} is not smaller than the tolerance {tol}")
        if abs(value - target) > tol - u:  # guard band (ISO/IEC 17025 decision rule): accept only inside tol - U
            raise EvidenceError(f"{c['id']}: {value} {c['unit']} is outside {target} +/- {tol}"
                                + (f" less the instrument uncertainty {u} (guard band)" if u else ""))
        if c.get("independent_reading", True):
            att = sub.get("attestation")
            if not att:
                raise EvidenceError(f"{c['id']}: the reading needs the reader's signature (independent_reading)")
            reading_sha = _sha(canonical({k: sub[k] for k in ("value", "unit", "instrument", "read_at")}).encode())
            check_attest(att, c.get("reader_role", "inspector"), reading_sha)
        return {"id": c["id"], "evidence": t, "value": value, "within": f"{target}+/-{tol}", "uncertainty": u,
                "certificate": inst["certificate"], "read_by": (sub.get("attestation") or {}).get("signer")}
    if t == "file":
        h = check_blob()
        missing = [k for k in c["required_metadata"] if not sub.get("metadata", {}).get(k)]
        if missing:
            raise EvidenceError(f"{c['id']}: file metadata missing: {', '.join(missing)}")
        return {"id": c["id"], "evidence": t, "sha256": h}
    if t == "document":
        h = check_blob()
        att = sub.get("attestation") or {}
        check_attest(att, c["approver_role"], h)
        return {"id": c["id"], "evidence": t, "sha256": h, "approved_by": att["signer"]}
    if t == "record":
        if c.get("fetch"):
            try:
                body = FETCHERS[c["fetch"]["kind"]](c, sub.get("ref", {}))
            except EvidenceError:
                raise
            except Exception as e:
                raise EvidenceError(f"{c['id']}: {c['system']} could not be fetched ({type(e).__name__})")
            if not re.search(c["fetch"].get("expect", "."), body):
                raise EvidenceError(f"{c['id']}: {c['system']} record does not show the expected state")
            return {"id": c["id"], "evidence": t, "fetched_sha256": _sha(body.encode())}
        att = sub.get("attestation")
        if not att:
            raise EvidenceError(f"{c['id']}: {c['system']} cannot be fetched; an attestation is required")
        check_attest(att, c.get("role", "verifier"), _sha(canonical(sub.get("ref", {})).encode()))
        return {"id": c["id"], "evidence": t, "attested_by": att["signer"]}
    if t == "attestation":
        att = sub.get("attestation") or {}
        if att.get("statement") != c["statement"]:
            raise EvidenceError(f"{c['id']}: the signed statement differs from the spec's statement")
        check_attest(att, c["role"])
        return {"id": c["id"], "evidence": t, "attested_by": att["signer"]}
    raise EvidenceError(f"unknown evidence type {t}")
