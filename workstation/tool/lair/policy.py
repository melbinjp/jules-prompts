"""The owner's policy floor, kept in the read-only roster under "policy" (per class, "*" for all).

  min_tier             lowest tier a task of this class may use (the queue registration can raise it)
  min_criteria         at least this many acceptance criteria
  max_tolerance        {quantity: largest tolerance allowed}
  allow_doer_reading   may a measurement set independent_reading: false (default false)
  roles                roles a spec may name as approver/reader/attester (default: any roster role)
  spec_approval_tiers  tiers whose spec needs a non-doer approval before prepare (default standard, full)
"""
from __future__ import annotations

TIERS = ["basic", "standard", "full"]


def for_class(roster, cls: str) -> dict:
    pol = getattr(roster, "policy", {}) or {}
    return {**pol.get("*", {}), **pol.get(cls, {})}


def floor(roster, cls: str, project_tier: str) -> str:
    want = for_class(roster, cls).get("min_tier", "basic")
    return max([want, project_tier], key=TIERS.index)


def check_spec(spec: dict, roster, cls: str) -> list[str]:
    pol = for_class(roster, cls)
    out = []
    crit = [c for c in spec["acceptance"] if c.get("class", spec["class"]) in (cls, "hybrid")] \
        if spec["class"] == "hybrid" else spec["acceptance"]
    if len(crit) < pol.get("min_criteria", 1):
        out.append(f"{cls}: policy needs at least {pol['min_criteria']} acceptance criteria")
    for c in crit:
        if c["evidence"] == "measurement":
            mx = pol.get("max_tolerance", {}).get(c.get("quantity"))
            if mx is not None and float(c["tolerance"]) > float(mx):
                out.append(f"{c['id']}: tolerance {c['tolerance']} is looser than the owner's limit {mx} for {c['quantity']}")
            if c.get("independent_reading", True) is False and not pol.get("allow_doer_reading", False):
                out.append(f"{c['id']}: policy does not let the doer take this reading (independent_reading: false)")
        allowed = pol.get("roles")
        if allowed:
            for k in ("approver_role", "reader_role", "role"):
                if k in c and c[k] not in allowed:
                    out.append(f"{c['id']}: role '{c[k]}' is not one the owner allows ({', '.join(allowed)})")
    return out


def spec_needs_approval(roster, cls_list: list[str], tier: str) -> bool:
    return any(tier in for_class(roster, c).get("spec_approval_tiers", ["standard", "full"]) for c in cls_list)
