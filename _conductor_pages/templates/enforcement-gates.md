---
layout: guide
excerpt_separator: ""
title: "Gate workflows template"
description: "The reusable workflows of the quality-gates repository. Copy them as files; do not paraphrase. Replace <owner> with the repository owner, tag the first green version v1, and pin docproof to a commit under its upstream owner."
permalink: /conductor/templates/enforcement-gates.html
kind: template
file: "templates/enforcement-gates.md"
source_url: /.well-known/agent-skills/conductor/templates/enforcement-gates.md
toc: [{"id": "self-check", "title": "Self-check"}]
---
{% raw %}The reusable workflows of the `quality-gates` repository (`../guidance/enforcement.md §Phase 1:
build the enforcement repository`). Copy them as files; do not paraphrase. Replace `<owner>` with
the repository owner, tag the first green version `v1`, and pin `docproof` to a commit under its upstream owner. Each step's exit code
is the tool's; the self-check fails a caller that hides one.

| Workflow | Jobs | Tier switch |
|---|---|---|
| `gate-node.yml` | secrets, verify (lint, typecheck, tests, coverage floor, build), audit, deadcode, codescan, docs, self-check | `tier` input |
| `gate-python.yml` | the same with ruff, mypy, pytest-cov, pip-audit, vulture and pylint | `tier` input |
| `gate-static.yml` | secrets, eslint, html-validate, local link check, codescan, docs, self-check | `tier` input |
| `gate-secrets.yml`, `gate-codescan.yml`, `gate-docs.yml` | shared jobs called by the three above | |
| `gate-self-check.yml` | silent exits, skipped tests, contract block present | always |
| `fixtures.yml` | runs `scripts/run_fixtures.py`: every planted defect must be red | monthly and on change |

A repository whose scripts are named differently adds `lint`, `typecheck`, `test` and `build`
scripts that call its real tools; the gate does not learn each repository's names.

## Self-check {#self-check}

The patterns a caller may not contain, and why each hides a failure, are in `gate-self-check.yml`
below. `continue-on-error: true` and `|| true` make a red step green; a pipe to `tee` returns tee's
exit code; `--passWithNoTests` and a skipped test turn absence into success
(`../guidance/software.md §Pipelines that can fail`).

### `.github/workflows/gate-node.yml`

```yaml
# Reusable gate for Node projects. Call from a repository with:
#   uses: <owner>/quality-gates/.github/workflows/gate-node.yml@<pinned-sha>
# Every step's exit code is the tool's. Do not add continue-on-error or `|| true` anywhere.
name: gate-node
on:
  workflow_call:
    inputs:
      tier: { type: string, default: full }          # full | standard | basic
      node-version: { type: string, default: "20" }
      working-directory: { type: string, default: "." }
      coverage-floor: { type: number, default: 70 }    # percent of lines
      audit-level: { type: string, default: high }

permissions:
  contents: read

jobs:
  secrets:
    uses: <owner>/quality-gates/.github/workflows/gate-secrets.yml@v1

  verify:
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: "${{ inputs.working-directory }}" } }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: "${{ inputs.node-version }}", cache: npm, cache-dependency-path: "${{ inputs.working-directory }}/package-lock.json" }
      - run: npm ci
      - name: Lint
        run: npm run lint
      - name: Typecheck
        if: inputs.tier != 'basic'
        run: npm run typecheck
      - name: Tests with coverage
        if: inputs.tier != 'basic'
        run: npm test -- --coverage
      - name: Coverage floor
        if: inputs.tier == 'full'
        run: |
          set -euo pipefail
          f=coverage/coverage-summary.json
          test -f "$f" || { echo "::error::$f missing: configure the json-summary coverage reporter"; exit 1; }
          pct=$(node -p "require('./$f').total.lines.pct")
          echo "lines covered: $pct% (floor ${{ inputs.coverage-floor }}%)"
          node -e "process.exit($pct >= ${{ inputs.coverage-floor }} ? 0 : 1)"
      - name: Build
        if: inputs.tier != 'basic'
        run: npm run build --if-present

  audit:
    if: inputs.tier != 'basic'
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: "${{ inputs.working-directory }}" } }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: "${{ inputs.node-version }}" }
      - run: npm audit --omit=dev --audit-level=${{ inputs.audit-level }}

  deadcode:
    if: inputs.tier == 'full'
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: "${{ inputs.working-directory }}" } }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: "${{ inputs.node-version }}" }
      - run: npm ci
      - name: Circular imports
        run: npx --yes madge@8 --circular --extensions js,jsx,ts,tsx src
      - name: Unused files, exports and dependencies
        run: npx --yes knip@5
      # Duplicate class members are caught by ESLint `no-dupe-class-members`, required by the
      # contract's lint config; the Lint step above fails on them.

  codescan:
    if: inputs.tier != 'basic'
    uses: <owner>/quality-gates/.github/workflows/gate-codescan.yml@v1
    with: { language: javascript-typescript }
    permissions: { contents: read, security-events: write, actions: read }

  docs:
    if: inputs.tier != 'basic'
    uses: <owner>/quality-gates/.github/workflows/gate-docs.yml@v1

  self-check:
    uses: <owner>/quality-gates/.github/workflows/gate-self-check.yml@v1
```

### `.github/workflows/gate-python.yml`

```yaml
# Reusable gate for Python projects. Expects ruff, mypy and pytest-cov available from the
# project's dev requirements (requirements-dev.txt or the `dev` extra in pyproject.toml).
name: gate-python
on:
  workflow_call:
    inputs:
      tier: { type: string, default: full }
      python-version: { type: string, default: "3.12" }
      working-directory: { type: string, default: "." }
      coverage-floor: { type: number, default: 70 }
      source-dir: { type: string, default: "src" }

permissions:
  contents: read

jobs:
  secrets:
    uses: <owner>/quality-gates/.github/workflows/gate-secrets.yml@v1

  verify:
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: "${{ inputs.working-directory }}" } }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "${{ inputs.python-version }}", cache: pip }
      - name: Install
        run: |
          set -euo pipefail
          python -m pip install --upgrade pip
          if [ -f requirements-dev.txt ]; then pip install -r requirements-dev.txt;
          elif [ -f pyproject.toml ]; then pip install -e ".[dev]";
          else pip install -r requirements.txt ruff mypy pytest pytest-cov; fi
      - name: Lint
        run: ruff check . && ruff format --check .
      - name: Typecheck
        if: inputs.tier != 'basic'
        run: mypy ${{ inputs.source-dir }}
      - name: Tests with coverage
        if: inputs.tier != 'basic'
        run: |
          set -euo pipefail
          floor=0
          if [ "${{ inputs.tier }}" = "full" ]; then floor=${{ inputs.coverage-floor }}; fi
          python -m pytest --cov=${{ inputs.source-dir }} --cov-report=term-missing --cov-fail-under=$floor
      # pytest exits 5 when it collected no tests; that is a failure here, not a pass.

  audit:
    if: inputs.tier != 'basic'
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: "${{ inputs.working-directory }}" } }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "${{ inputs.python-version }}" }
      - run: pip install pip-audit
      - name: Dependency audit
        run: |
          set -euo pipefail
          if [ -f requirements.txt ]; then pip-audit -r requirements.txt --strict; else pip-audit --strict .; fi

  deadcode:
    if: inputs.tier == 'full'
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: "${{ inputs.working-directory }}" } }
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "${{ inputs.python-version }}" }
      - run: pip install vulture pylint
      - name: Unused code
        run: vulture ${{ inputs.source-dir }} --min-confidence 80
      - name: Duplicate definitions and code
        run: pylint ${{ inputs.source-dir }} --disable=all --enable=function-redefined,duplicate-code

  codescan:
    if: inputs.tier != 'basic'
    uses: <owner>/quality-gates/.github/workflows/gate-codescan.yml@v1
    with: { language: python }
    permissions: { contents: read, security-events: write, actions: read }

  docs:
    if: inputs.tier != 'basic'
    uses: <owner>/quality-gates/.github/workflows/gate-docs.yml@v1

  self-check:
    uses: <owner>/quality-gates/.github/workflows/gate-self-check.yml@v1
```

### `.github/workflows/gate-static.yml`

```yaml
# Reusable gate for static sites (plain HTML/CSS/JS, GitHub Pages). No build step assumed.
name: gate-static
on:
  workflow_call:
    inputs:
      tier: { type: string, default: standard }
      site-dir: { type: string, default: "." }

permissions:
  contents: read

jobs:
  secrets:
    uses: <owner>/quality-gates/.github/workflows/gate-secrets.yml@v1

  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: "20" }
      - name: Lint JS
        run: npx --yes eslint@9 "${{ inputs.site-dir }}" --no-warn-ignored
        # Requires the repository's eslint.config.js (from the template) with no-dupe-class-members.
      - name: Validate HTML
        if: inputs.tier != 'basic'
        run: npx --yes html-validate@8 "${{ inputs.site-dir }}/**/*.html"
      - name: Broken local links and assets
        if: inputs.tier != 'basic'
        run: npx --yes linkinator@6 "${{ inputs.site-dir }}" --recurse --skip "^https?://"

  codescan:
    if: inputs.tier != 'basic'
    uses: <owner>/quality-gates/.github/workflows/gate-codescan.yml@v1
    with: { language: javascript-typescript }
    permissions: { contents: read, security-events: write, actions: read }

  docs:
    if: inputs.tier != 'basic'
    uses: <owner>/quality-gates/.github/workflows/gate-docs.yml@v1

  self-check:
    uses: <owner>/quality-gates/.github/workflows/gate-self-check.yml@v1
```

### `.github/workflows/gate-secrets.yml`

```yaml
name: gate-secrets
on: { workflow_call: {} }
permissions: { contents: read }
jobs:
  gitleaks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - name: Gitleaks (full history)
        run: |
          set -euo pipefail
          v=8.21.2
          curl -fsSL "https://github.com/gitleaks/gitleaks/releases/download/v$v/gitleaks_${v}_linux_x64.tar.gz" | tar xz gitleaks
          ./gitleaks git . --redact --verbose --exit-code 1
```

### `.github/workflows/gate-codescan.yml`

```yaml
# CodeQL is free for public repositories. For a private repository without GitHub Advanced
# Security, set `engine: semgrep`.
name: gate-codescan
on:
  workflow_call:
    inputs:
      language: { type: string, required: true }
      engine: { type: string, default: codeql }   # codeql | semgrep
permissions: { contents: read, security-events: write, actions: read }
jobs:
  codeql:
    if: inputs.engine == 'codeql'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: github/codeql-action/init@v3
        with: { languages: "${{ inputs.language }}", queries: security-extended }
      - uses: github/codeql-action/analyze@v3
  semgrep:
    if: inputs.engine == 'semgrep'
    runs-on: ubuntu-latest
    container: { image: semgrep/semgrep }
    steps:
      - uses: actions/checkout@v4
      - run: semgrep scan --config p/default --config p/secrets --error
```

### `.github/workflows/gate-docs.yml`

```yaml
# docproof: README and docs claims checked against the repository. It needs full history; a
# shallow clone makes it skip every path judgement.
name: gate-docs
on: { workflow_call: {} }
permissions: { contents: read }
jobs:
  docproof:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - uses: <owner>/docproof@<pinned-sha>   # pin to a commit; docproof has no release tags yet
        with: { fail-on-findings: "true" }
```

### `.github/workflows/gate-self-check.yml`

```yaml
# Fails when the calling repository can report success while a check failed.
name: gate-self-check
on: { workflow_call: {} }
permissions: { contents: read }
jobs:
  no-silent-exits:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Silent exits in workflows
        run: |
          set -euo pipefail
          pat='continue-on-error:[[:space:]]*true|\|\|[[:space:]]*true|\|\|[[:space:]]*exit[[:space:]]+0|\|[[:space:]]*tee[[:space:]]|--passWithNoTests'
          if grep -rEn "$pat" .github/workflows; then
            echo "::error::A workflow step can hide a failure. Remove the pattern above."; exit 1
          fi
      - name: Skipped tests
        run: |
          set -euo pipefail
          pat='(it|test|describe)\.skip\(|xit\(|@pytest\.mark\.skip|pytest\.skip\(|unittest\.skip'
          if grep -rEn --exclude-dir={node_modules,.git,vendor,dist} "$pat" .; then
            echo "::error::Skipped tests found. Fix or delete them (harness/AGENTS.md §Prove it can fail)."; exit 1
          fi
      - name: Contract block present
        run: |
          grep -q '<!-- quality-gates:contract:begin' AGENTS.md || { echo "::error::AGENTS.md has no quality-gates contract block"; exit 1; }
```

### `.github/workflows/fixtures.yml`

```yaml
# CI of quality-gates itself: each planted defect must turn its job red; the clean fixture green.
name: fixtures
on:
  push:
  pull_request:
  schedule: [{ cron: "0 3 1 * *" }]
permissions: { contents: read }
jobs:
  expect:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python scripts/run_fixtures.py
```

### `.github/workflows/contract-drift.yml`

```yaml
# Weekly: clone each listed repository read-only and report contract drift. Opening fix PRs is
# a separate, owner-authorised step (sync_contract.py --write on a branch, one PR per repo).
name: contract-drift
on:
  schedule: [{ cron: "0 4 * * 1" }]
  workflow_dispatch:
permissions: { contents: read }
jobs:
  drift:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Clone listed repositories
        run: |
          set -euo pipefail
          mkdir -p ../repos
          for r in $(python3 -c "import json;print(' '.join(json.load(open('repos.json'))))"); do
            git clone --depth 1 "https://github.com/${{ github.repository_owner }}/$r" "../repos/$r"
          done
      - run: python3 scripts/sync_contract.py --check repos.json ../repos
```

### `scripts/run_fixtures.py`

```python
#!/usr/bin/env python3
"""Run each gate check against the planted-defect fixtures and require the expected verdict.

fixtures/<name>/expect.json: {"command": "<the gate step's command>", "expect": "fail" | "pass"}
A fixture expected to fail that passes means the gate stopped checking: exit 1.
"""
import json, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent / "fixtures"
bad = 0
cases = sorted(root.glob("*/expect.json"))
if not cases:
    print("no fixtures found: a gate with no fixtures is unproven")
    sys.exit(1)
for spec_path in cases:
    spec = json.loads(spec_path.read_text())
    rc = subprocess.run(spec["command"], shell=True, cwd=spec_path.parent).returncode
    got = "pass" if rc == 0 else "fail"
    ok = got == spec["expect"]
    bad += not ok
    print(f"{'ok  ' if ok else 'BAD '} {spec_path.parent.name}: expected {spec['expect']}, got {got} (exit {rc})")
print(f"{len(cases) - bad} of {len(cases)} fixtures gave the expected verdict")
sys.exit(1 if bad else 0)
```
{% endraw %}
