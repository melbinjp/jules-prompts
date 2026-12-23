"""DSSE envelopes around in-toto Statements, signed with Ed25519.

Envelope (DSSE v1): {"payloadType", "payload": base64(statement), "signatures": [{"keyid", "sig"}]}.
The signature covers PAE(payloadType, payload) = "DSSEv1 <len(type)> <type> <len(body)> <body>".
Statement (in-toto v1): {"_type", "subject": [{"name", "digest": {"sha256"}}], "predicateType", "predicate"}.
Anyone with the service public key can check a copy of the chain, anywhere.
"""
from __future__ import annotations

import base64
import hashlib
import json

PAYLOAD_TYPE = "application/vnd.in-toto+json"
STATEMENT = "https://in-toto.io/Statement/v1"


class SignatureError(Exception):
    pass


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def pae(payload_type: str, body: bytes) -> bytes:
    t = payload_type.encode()
    return b"DSSEv1 %d %s %d %s" % (len(t), t, len(body), body)


def keyid(public_b64: str) -> str:
    return hashlib.sha256(base64.b64decode(public_b64)).hexdigest()[:16]


def public_of(private_b64: str) -> str:
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_b64))
    return base64.b64encode(k.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)).decode()


def statement(name: str, digest: str, predicate_type: str, predicate: dict) -> dict:
    return {"_type": STATEMENT, "subject": [{"name": name, "digest": {"sha256": digest}}],
            "predicateType": predicate_type, "predicate": predicate}


def sign(private_b64: str, stmt: dict) -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    body = canonical(stmt).encode()
    k = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_b64))
    sig = k.sign(pae(PAYLOAD_TYPE, body))
    return {"payloadType": PAYLOAD_TYPE, "payload": base64.b64encode(body).decode(),
            "signatures": [{"keyid": keyid(public_of(private_b64)), "sig": base64.b64encode(sig).decode()}]}


def open_envelope(env: dict, public_b64: str) -> dict:
    """Verify the envelope with the given key and return its statement."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if env.get("payloadType") != PAYLOAD_TYPE:
        raise SignatureError("unexpected payloadType")
    try:
        body = base64.b64decode(env["payload"])
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_b64))
    except Exception as e:
        raise SignatureError(f"malformed envelope or key ({type(e).__name__})")
    kid = keyid(public_b64)
    for s in env.get("signatures", []):
        if s.get("keyid") != kid:
            continue
        try:
            key.verify(base64.b64decode(s["sig"]), pae(PAYLOAD_TYPE, body))
        except Exception:
            raise SignatureError("record signature does not verify: the record was not written by the lair service")
        return json.loads(body)
    raise SignatureError("record is not signed by the lair service key")
