#!/usr/bin/env python3
"""Render the quality contract into each repository's AGENTS.md and report drift.

Usage:
  sync_contract.py --check  <repos.json> <root>   # exit 1 if any repo's block differs
  sync_contract.py --write  <repos.json> <root>   # rewrite the block in place (local clones)

repos.json: {"<repo-dir>": {"tier": "full", "verify": "npm run verify"}, ...}
Only text between the contract markers is touched; project rules outside it are preserved.
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
TEMPLATE = (HERE / "contract" / "AGENTS.contract.md").read_text(encoding="utf-8")
BLOCK = re.compile(r"<!-- quality-gates:contract:begin.*?<!-- quality-gates:contract:end -->\n?", re.S)


def render(tier: str, verify: str) -> str:
    return TEMPLATE.replace("{{TIER}}", tier).replace("{{VERIFY_COMMAND}}", verify)


def main() -> int:
    if len(sys.argv) != 4 or sys.argv[1] not in ("--check", "--write"):
        print(__doc__)
        return 2
    mode, repos, root = sys.argv[1], json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3])
    drift = 0
    for name, cfg in repos.items():
        path = root / name / "AGENTS.md"
        want = render(cfg["tier"], cfg["verify"])
        have = path.read_text(encoding="utf-8") if path.exists() else ""
        new = BLOCK.sub(want, have, count=1) if BLOCK.search(have) else want + ("\n" + have if have else "")
        if new == have:
            print(f"in step   {name}")
            continue
        drift += 1
        if mode == "--write":
            path.write_text(new, encoding="utf-8")
            print(f"written   {name}")
        else:
            print(f"DRIFT     {name}")
    return 1 if (drift and mode == "--check") else 0


if __name__ == "__main__":
    sys.exit(main())
