---
layout: guide
excerpt_separator: ""
title: "Per-repository contract template"
description: "The block every repository's AGENTS.md carries, about 30 lines, rendered from one source by sync_contract.py. Project-specific rules go below the block and are never overwritten. The contract states what the gate enforces; it is not the enforcement."
permalink: /conductor/templates/enforcement-contract.html
kind: template
file: "templates/enforcement-contract.md"
source_url: /.well-known/agent-skills/conductor/templates/enforcement-contract.md
toc: []
---
{% raw %}The block every repository's `AGENTS.md` carries, about 30 lines, rendered from one source by
`sync_contract.py` (`../guidance/enforcement.md §Phase 1: build the enforcement repository`).
Project-specific rules go below the block and are never overwritten. The contract states what
the gate enforces; it is not the enforcement.

- `{{TIER}}` and `{{VERIFY_COMMAND}}` come from `repos.json`. The verify command is the
  repository's real one, read from its lockfile and workflows, not a guess.
- `--check` reports drift and is what the weekly `contract-drift` workflow runs. `--write` is used
  on a branch, one pull request per repository.

### `contract/AGENTS.contract.md`

```markdown
<!-- quality-gates:contract:begin v1 (synced from quality-gates; edit there, not here) -->
## Quality contract (tier: {{TIER}})

The merge gate is `.github/workflows/gates.yml`. It is the standard; this text explains it.

- **Verify before you report:** `{{VERIFY_COMMAND}}`. Report its real exit code and output.
- **Done means:** the gate is green on your pull request, the change has a test that you saw
  fail before your fix, and the PR template's checklist is filled with evidence, not ticks.
- **Every item ends as** verified, failed, not verified (say why), not applicable (with the
  decision) or exception (who authorised it, scope, expiry). End with the count.
- **Never:** `continue-on-error`, `|| true`, a skipped or deleted-to-pass test, a lowered
  coverage floor, a disabled lint rule, or editing this block or `gates.yml`. The gate fails
  on them. Ask the owner instead.
- **Secrets:** never in code, logs or commits. Use `.env` (ignored) and `.env.example` (names
  only). A leaked value is rotated, not just deleted.
- **Dependencies:** add only with a reason in the PR; pin via the lockfile; no new dependency
  with a known high or critical advisory.
- **Scope:** one issue, one pull request. Unrelated fixes go in their own pull request.
- **Unknowns:** an unreproduced bug is not fixed; a doc path or command you did not run is
  marked not verified.
- **Review:** an agent's pull request is merged after review by someone other than its author.
- **Project rules:** below this block. Deep guidance: the conductor
  (`conductor/SKILL.md`, `guidance/software.md`).
<!-- quality-gates:contract:end -->
```

### `scripts/sync_contract.py`

```python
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
```

### `repos.json`

```json
{
  "primary-app":   {"tier": "full",     "stack": "node",   "verify": "npm run verify"},
  "fullstack-app": {"tier": "full",     "stack": "python", "verify": "make verify"},
  "web-app":       {"tier": "full",     "stack": "node",   "verify": "npm run verify"},
  "api-service":   {"tier": "full",     "stack": "python", "verify": "python -m pytest --cov"},
  "graphics-app":  {"tier": "full",     "stack": "node",   "verify": "npm run verify"},
  "mcp-server":    {"tier": "full",     "stack": "python", "verify": "python -m pytest --cov"},
  "cli-tool-a":    {"tier": "standard", "stack": "python", "verify": "python -m pytest"},
  "cli-tool-b":    {"tier": "standard", "stack": "python", "verify": "python -m pytest"},
  "node-tool-a":   {"tier": "standard", "stack": "node",   "verify": "npm test"},
  "node-tool-b":   {"tier": "standard", "stack": "node",   "verify": "npm test"},
  "static-site":   {"tier": "standard", "stack": "node",   "verify": "npm run build"},
  "scripts-repo":  {"tier": "basic",    "stack": "static", "verify": "npx eslint ."},
  "prototype-a":   {"tier": "basic",    "stack": "static", "verify": "npx eslint ."},
  "prototype-b":   {"tier": "basic",    "stack": "static", "verify": "npx eslint ."},
  "prototype-c":   {"tier": "basic",    "stack": "static", "verify": "npx eslint ."},
  "prototype-d":   {"tier": "basic",    "stack": "static", "verify": "npx eslint ."}
}
```
{% endraw %}
