---
layout: guide
excerpt_separator: ""
title: "Software adapter, server side: accounts, rulesets, evidence, reviewer and watchdog"
description: "For software projects only: GitHub is the software adapter's server side, one plugin of the workstation. Other classes are judged by the workstation tool's evidence verification and sign-off alone."
permalink: /conductor/templates/workstation-server.html
kind: template
file: "templates/workstation-server.md"
source_url: /.well-known/agent-skills/conductor/templates/workstation-server.md
toc: [{"id": "accounts", "title": "Accounts"}, {"id": "ruleset", "title": "Ruleset"}, {"id": "workflows", "title": "Workflows"}]
---
{% raw %}For software projects only: GitHub is the software adapter's server side, one plugin of the
workstation (`../guidance/workstation.md §Project classes and adapters`). Other classes are judged
by the workstation tool's evidence verification and sign-off alone.
The workflow and ruleset files are in the kit's quality-gates folder; this file says how they fit.

## Accounts {#accounts}

| Account | Holds | Can | Cannot |
|---|---|---|---|
| owner (<owner>) | admin | everything; owns the roster in quality-gates | (is the residual risk) |
| agent bot | fine-grained token: contents and pull requests write on listed repos | push task branches, open PRs | admin, approve, bypass rules, edit rulesets |
| reviewer bot | its signing key as a CI secret; token: pull requests write | sign or reject evidence packs, comment | push, merge |
| watchdog | token: administration and contents read | read rules, files, runs | any write |

Agents on the workstation use the agent bot's token, never the owner's login. The owner's own token is
not stored where an agent's shell can read it.

## Ruleset {#ruleset}

One approval system: the workstation sign-off. The main-gate ruleset has no bypass actors and requires a
pull request (zero GitHub approvals), resolved threads, linear history, and the gate, secrets,
self-check and evidence checks. The evidence check is what approves: it fails unless the pack
carries the tier's valid sign-offs. GitHub ignores code-owner review when the approval count is
zero, so it is off. The merge queue is optional (`optional-merge-queue.json`, organisation
repositories only); the evidence check runs on merge-group events too and fails if it cannot find
the pull request. Check names are copied from the first green run.

## Workflows {#workflows}

- **gate-evidence**: runs on every PR from a `task/<id>` branch and on merge groups. Checks out
  quality-gates at the pinned commit, installs the workstation CLI (`lair`) from the hash lock, runs `lair verify-pack` on
  the committed chain.json with the roster from that commit, then `lair ci-verify`: the spec matches,
  nothing but chain.json changed after verify, protected paths come from the base, every command
  is re-run on the head and must fail on the merge base. Branch names reach the shell only through
  environment variables.
- **reviewer**: an agent on the reviewer bot account, given the diff, spec and pack and only
  `../guidance/software.md §Reviewing an agent's change` and `../guidance/software.md §Security of agent-written code`.
  The reviewer command is chosen at install (`.github/reviewer/run.sh`); to count as a sign-off it
  must sign the pack with the reviewer bot's signing key (`lair payload --kind signoff`, `lair sign`)
  and exit non-zero to reject.
- **watchdog**: daily, read-only. For every repository in the registry: ruleset rules present,
  required checks present, gates pinned to the expected commit with no silent exits, CODEOWNERS
  covering the gate folder, the contract block present, last gate run on main green. Findings go
  to the job summary.
{% endraw %}
