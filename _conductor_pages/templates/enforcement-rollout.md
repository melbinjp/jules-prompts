---
layout: guide
excerpt_separator: ""
title: "Rollout plan template"
description: "Phase 2 of ../guidance/enforcement.md: one pull request per repository, in this order. The stack and starting state are from the initial repository survey; check them against what runs before changing anything."
permalink: /conductor/templates/enforcement-rollout.html
kind: template
file: "templates/enforcement-rollout.md"
source_url: /.well-known/agent-skills/conductor/templates/enforcement-rollout.md
toc: [{"id": "each-pull-request", "title": "Each pull request"}]
---
{% raw %}Phase 2 of `../guidance/enforcement.md`: one pull request per repository, in this order. The
stack and starting state are from the initial repository survey; check them against what runs
before changing anything (`../SKILL.md §1. Classify the project`).

| # | Repository | Stack | Gate | Tier | Starting state (survey) | First-PR notes |
|---|---|---|---|---|---|---|
| 1 | `<primary-app>` | Node | node | full | ci + staging, Dependabot, AGENTS.md, QUALITY.md | Keep its QUALITY.md lanes; replace ci.yml's checks with the gate call; if an unpublished integration branch is active, ask which base to target |
| 2 | `<fullstack-app>` | FastAPI + React | python (backend) + node (frontend) | full | ci with tests and lint, SECURITY.md | Two jobs in gates.yml with `working-directory` |
| 3 | `<frontend-app>` | Vite/JS | node | full | deploy only, eslint, AGENT.md | Rename AGENT.md to AGENTS.md; gate must run before deploy (`needs: gate`) |
| 3 | `<api-service>` | FastAPI | python | full | no tests in CI; deploy sync on push | Make sync job `needs: gate`; tests exist in `tests/` but never run in CI |
| 4 | `<graphics-app>` | Three.js, webpack | node | full | ci.yml, audit lists dead UI, duplicate methods, orphans | Expect deadcode and lint red on real code: fix in separate PRs or record exceptions with expiry |
| 5 | `<mcp-server>` | Python MCP server | python | full | strongest: ci, pre-commit, Dependabot, CodeRabbit | Mostly the gate call and contract; remove auto-merge unless it waits on the gate |
| 6 | `<public-tool-a>, <public-tool-b>` | Python / Node | per stack | standard | mixed | One PR each |
| 7 | `<scripts-repo-a>, <scripts-repo-b>, <prototype-a>` | static / mixed | static or per stack | basic (lint + secrets) | mostly no CI | Batch in any order; each still its own PR |

Local-only and archived repositories are not rolled out;
record that decision in `repos.json` notes rather than leaving them unlisted.

## Each pull request {#each-pull-request}

1. **Branch** `gates/adopt-v1`. Read the lockfile, existing workflows and scripts; record the real
   verify command in `repos.json`.
2. **Add** `gates.yml`, the contract block (`sync_contract.py --write`), `.github/dependabot.yml`,
   `.pre-commit-config.yaml`, SECURITY.md, `.env.example`, QUALITY.md and the PR template.
   Missing `lint`, `typecheck`, `test` or `build` scripts are added as thin wrappers. Nothing else.
3. **Prove red.** One throwaway commit planting one defect per required job: a fake key
   (`AKIA` + 16 characters) for secrets, an unused variable for lint, a type error, a failing
   assertion, a vulnerable pinned version for audit, an orphan file for deadcode, a README link to
   a missing path for docs, `continue-on-error: true` in a workflow for self-check. Link the red
   run, showing each job red. Revert the commit.
4. **Prove green** on the real code. A job red on existing code: fix in a separate PR first, or
   add an exception to QUALITY.md with owner, scope and expiry. Never lower a floor or disable a
   rule to pass. Set the coverage floor at the measured value rounded down, not at 70 by default.
5. **Report** each job: verified, failed, not verified, not applicable or exception, with the count
   and both run links.
6. **After merge**, the owner applies `main-gate.json` with the check names from the green run.
{% endraw %}
