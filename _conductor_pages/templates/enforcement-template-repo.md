---
layout: guide
excerpt_separator: ""
title: "Template repository contents"
description: "What a new project starts from, and what Phase 2 adds to an existing one. Keep the template/ folder of quality-gates as a GitHub template repository. A new project picks one gate line in gates.yml and its tier; it starts with the contract, and with nothing to retrofit."
permalink: /conductor/templates/enforcement-template-repo.html
kind: template
file: "templates/enforcement-template-repo.md"
source_url: /.well-known/agent-skills/conductor/templates/enforcement-template-repo.md
toc: []
---
{% raw %}What a new project starts from, and what Phase 2 adds to an existing one
(`../guidance/enforcement.md §Phase 2: roll out per project`). Keep the `template/` folder of
`quality-gates` as a GitHub template repository. A new project picks one gate line in `gates.yml`
and its tier; it starts with the contract, and with nothing to retrofit.

### `template/.github/workflows/gates.yml`

```yaml
# The merge gate. Pick the one line for the stack; the tier comes from quality-gates/repos.json.
name: gates
on:
  pull_request:
  push: { branches: [main] }
permissions: { contents: read, security-events: write, actions: read }
jobs:
  gate:
    uses: <owner>/quality-gates/.github/workflows/gate-node.yml@v1   # or gate-python.yml / gate-static.yml
    with:
      tier: full
      coverage-floor: 70
```

### `template/.github/pull_request_template.md`

```markdown
## What and why
<!-- One issue. Link it. One sentence on the outcome a user sees. -->
Closes #

## Definition of done (each line: verified / failed / not verified + why / not applicable + decision / exception + who, scope, expiry)
- [ ] Gate green on this PR (link the run):
- [ ] A test for this change was seen failing before the fix (paste the red output or link):
- [ ] Error and failure paths exercised, not only the happy path:
- [ ] No new secret, `.env` value or token in the diff; `.env.example` updated if config changed:
- [ ] New or changed dependencies listed with reason; audit clean:
- [ ] Docs and README match the change (docproof green):
- [ ] Nothing unrelated in this PR:
- [ ] Reviewed by someone other than the author:

**Count:** _ verified, _ failed, _ not verified, _ not applicable, _ exception of _ items.
```

### `template/.github/dependabot.yml`

```yaml
version: 2
updates:
  - package-ecosystem: npm          # or pip; keep one block per manifest
    directory: "/"
    schedule: { interval: weekly }
    open-pull-requests-limit: 5
    groups: { minor-and-patch: { update-types: [minor, patch] } }
  - package-ecosystem: github-actions
    directory: "/"
    schedule: { interval: weekly }
```

### `template/.pre-commit-config.yaml`

```yaml
# Local first line; the gate is the authority. Install: pip install pre-commit && pre-commit install
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.6.0
    hooks:
      - id: check-yaml
      - id: check-json
      - id: check-merge-conflict
      - id: check-added-large-files
        args: ["--maxkb=500"]
      - id: detect-private-key
      - id: end-of-file-fixer
      - id: trailing-whitespace
  - repo: https://github.com/gitleaks/gitleaks
    rev: v8.21.2
    hooks:
      - id: gitleaks
  # Python projects:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.6.9
    hooks:
      - id: ruff
      - id: ruff-format
```

### template/SECURITY.md

```markdown
# Security policy

## Reporting a vulnerability
Use GitHub's private vulnerability reporting on this repository (Security → Report a
vulnerability). Do not open a public issue. Expect an acknowledgement within 3 working days.

## Supported versions
Only the latest release on `main` receives fixes.

## How this project is checked
Every pull request runs secret scanning (gitleaks, full history), code scanning (CodeQL or
semgrep) and a dependency audit, through the `gates` workflow. Dependabot raises dependency
updates weekly. Secrets live outside the repository; `.env.example` lists names only.
```

### `template/.env.example`

```text
# Names only. Real values go in .env (git-ignored) or the deployment's secret store.
# One line per variable, with what it is for and where it is issued.
# EXAMPLE_API_KEY=   # used by src/clients/example.ts; issued at <provider dashboard>
```

### template/QUALITY.md

```markdown
# Quality: what this project must meet

- **Tier:** full | standard | basic (decided by: <owner>, <date>; from quality-gates/repos.json)
- **Verify command:** `<one command that runs lint, typecheck, tests and build locally>`
- **Coverage floor:** <n>% lines. Raised when real coverage exceeds it by 5 points; never lowered
  without an owner decision recorded here.

## Acceptance for a release
- <the observable behaviours a user relies on, each with how it is checked>

## Release lanes
- **Normal:** PR → gate green → independent review → merge → deploy from `main`.
- **Hotfix:** same gate; review may follow merge within 24 hours, recorded here.

## Exceptions in force
| Rule | Scope | Authorised by | Expires |
|---|---|---|---|
```

### `template/eslint.config.js`

```js
// Minimum lint config required by the contract. Extend; do not remove these rules.
import js from "@eslint/js";
export default [
  js.configs.recommended,
  { rules: { "no-dupe-class-members": "error", "no-unused-vars": "error", "no-console": ["error", { allow: ["warn", "error"] }] } },
];
```

### template/AGENTS.md

```markdown
<!-- quality-gates:contract:begin v1 (synced from quality-gates; edit there, not here) -->
(rendered by scripts/sync_contract.py)
<!-- quality-gates:contract:end -->

## Project rules
<!-- Real commands, layout and constraints for this project. Add a rule when evidence shows it is needed. -->
```
{% endraw %}
