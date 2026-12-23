"""lair verify-pack: check a task's exported chain anywhere, with only the owner's roster.

Domain-neutral. Run in CI for software (gate-evidence.yml, roster from the pinned quality-gates commit)
and by anyone receiving a physical or service handover. It trusts nothing in the file:

1. every record is a DSSE envelope signed by the service key named in the roster; links, digests and
   transitions hold
2. the chain reaches signoff (or done) and the sign-off is for the last verified pack
3. the pack recomputes to its hash; the spec approval (where the tier needs one) verifies
4. every sign-off signature verifies, the signers are independent of every doer and of every attester
   in the pack (four eyes), the tier's count and human rule hold
5. every attestation, document approval and independent reading in the submissions re-verifies, and
   measurements are inside tolerance less the instrument uncertainty
"""
from __future__ import annotations

import json
from pathlib import Path

from . import evidence as ev
from . import policy
from .core import SIGNOFFS, attesters, check_approval, check_chain, doers, last
from .core_util import GateError, canonical, sha256


class _Ctx:
    def __init__(self, task, ds, roster):
        self.task, self.doers, self.roster = task, ds, roster
        self.doer = sorted(ds)[0] if ds else ""
        self.blobs = None
        self.signed_hashes_only = True

    def run(self, cmd):  # commands are re-run by ci-verify, not here
        return {"exit": 0, "output_tail": "", "output_sha256": ""}


def _recheck(c: dict, sub: dict | None, ctx: _Ctx) -> None:
    """Signature and arithmetic checks that need no blobs, network or commands."""
    if c["evidence"] == "command" or (c["evidence"] == "record" and c.get("fetch")):
        return
    ev.verify(c, sub, ctx)


def verify_pack(chain: dict, roster: ev.Roster, need_signoff: bool = True) -> tuple[list[str], list[dict]]:
    problems: list[str] = []
    pub = roster.service.get("public_key")
    if not pub:
        return ["the roster names no lair service public key"], []
    try:
        recs = check_chain(chain["envelopes"], pub, chain.get("task"))
    except GateError as e:
        return [str(e)], []
    if not recs:
        return ["empty chain"], []
    task = recs[0]["task"]
    stages = [r["stage"] for r in recs]
    if need_signoff and not {"signoff", "done"} & set(stages):
        return [f"the chain ends at '{stages[-1]}'; it needs an independent sign-off before merge or handover"], recs
    v = last(recs, "verify")
    if not v:
        return ["no verify record"], recs
    pack, pack_sha = v["data"]["pack"], v["data"]["pack_sha256"]
    if sha256(canonical(pack)) != pack_sha:
        problems.append("pack hash does not recompute")
    if pack["chain"] != [r["hash"] for r in recs[:v["seq"]]]:
        problems.append("pack chain does not match the records before verify")
    spec, tier = recs[1]["data"]["spec"], recs[1]["data"]["tier"]
    ds = doers(recs)
    from .countermeasures import not_independent
    # spec approval
    cls_list = sorted({c.get("class", spec["class"]) for c in spec["acceptance"]}) if spec["class"] == "hybrid" else [spec["class"]]
    if policy.spec_needs_approval(roster, cls_list, tier):
        ok = 0
        for a in recs[2]["data"].get("spec_approvals", []):
            try:
                check_approval(a, "spec", task, recs[1]["data"]["spec_sha256"], "spec-approver", ds, roster,
                               frozenset(), not_independent)
                ok += 1
            except ev.EvidenceError as e:
                problems.append(f"spec approval by {a.get('signer')}: {e}")
        if not ok:
            problems.append(f"tier {tier} needs a verified non-doer spec approval")
    # sign-off
    so = last(recs, "signoff")
    if so:
        if so["seq"] != v["seq"] + 1 or so["data"]["pack_sha256"] != pack_sha:
            problems.append("the sign-off is not for the last verified pack")
        need, human = SIGNOFFS[tier]
        good = set()
        for a in so["data"]["signoffs"]:
            try:
                check_approval(a, "signoff", task, pack_sha, "signoff", ds, roster, attesters(pack), not_independent)
                good.add(a["signer"])
            except ev.EvidenceError as e:
                problems.append(f"sign-off by {a.get('signer')}: {e}")
        if len(good) < need:
            problems.append(f"tier {tier} needs {need} verified independent sign-off(s); {len(good)} verify")
        if human and not any(roster.verifiers.get(s, {}).get("kind") == "human" for s in good):
            problems.append("tier full needs a verified human sign-off")
    # evidence re-check
    ctx = _Ctx(task, set(pack["doers"]) | ds, roster)
    for c in spec["acceptance"]:
        try:
            _recheck(c, pack["submissions"].get(c["id"]), ctx)
        except ev.EvidenceError as e:
            problems.append(f"evidence {c['id']}: {e}")
        except (KeyError, TypeError, ValueError) as e:
            problems.append(f"evidence {c['id']}: malformed submission ({e})")
    return problems, recs


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(chain_path: str, roster_path: str) -> int:
    try:
        problems, _ = verify_pack(load(Path(chain_path)), ev.Roster.load(Path(roster_path)))
    except (OSError, ValueError, KeyError) as e:
        problems = [f"chain unreadable: {e}"]
    for p in problems:
        print(f"::error::{p}")
    print(f"verify-pack: {len(problems)} problem(s)")
    return 1 if problems else 0
