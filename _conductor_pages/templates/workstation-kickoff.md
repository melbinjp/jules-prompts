---
layout: guide
excerpt_separator: ""
title: "Workstation kickoff prompts"
description: "Paste one as the agent's task. Each assumes the conductor is installed in the repository."
permalink: /conductor/templates/workstation-kickoff.html
kind: template
file: "templates/workstation-kickoff.md"
source_url: /.well-known/agent-skills/conductor/templates/workstation-kickoff.md
toc: [{"id": "phase-1-build-quality-gates-and-install-the-workstation-kit", "title": "Phase 1: build quality-gates and install the workstation kit"}, {"id": "phase-2-adopt-the-workstation-in-one-repository", "title": "Phase 2: adopt the workstation in one repository"}, {"id": "adopt-the-workstation-in-a-non-software-project", "title": "Adopt the workstation in a non-software project"}, {"id": "dispatched-work-item-printed-by-lair-queue-claim", "title": "Dispatched work item (printed by lair queue claim)"}]
---
{% raw %}Paste one as the agent's task (`../guidance/workstation.md`). Each assumes the conductor is
installed in the repository.

## Phase 1: build quality-gates and install the workstation kit {#phase-1-build-quality-gates-and-install-the-workstation-kit}

```text
Build the quality-gates repository from conductor/guidance/enforcement.md and
conductor/guidance/workstation.md. Copy the kit's quality-gates folder and its workstation folder
(as quality-gates/workstation) exactly; adapt only owner names and pins. Run the workstation tests
and scripts/run_fixtures.py; both must pass, and one deliberately broken gate step must turn the
fixtures job red (link both runs). Do not install anything on the owner's machine, apply rulesets,
create accounts or push to other repositories: list those as owner actions with the exact
commands. Report each item as verified, failed, not verified, not applicable or exception, with
the count.
```

## Phase 2: adopt the workstation in one repository {#phase-2-adopt-the-workstation-in-one-repository}

```text
Adopt quality-gates and the workstation in <REPOSITORY> at tier <TIER>, as one pull request on
branch gates/adopt-workstation, following conductor/templates/enforcement-rollout.md and
conductor/templates/workstation-server.md. Add .lair/config.json with the repository's real verify
command (read from its lockfile and workflows), .github/workflows/gates.yml pinned to <GATE_SHA>,
.github/CODEOWNERS, the AGENTS.md contract block, Dependabot and pre-commit. Prove the gate red
with one planted defect per job and green on the real code (link both runs). Stop and list
failures on existing code rather than lowering any floor. Report with the count.
```

## Adopt the workstation in a non-software project {#adopt-the-workstation-in-a-non-software-project}

```text
Draft, for the owner to sign with lair queue register, the registration of <PROJECT FOLDER> with class <physical|service|hybrid> and tier <TIER>.
Write, for the owner's approval, the project's standing criteria: which measurements with which
instruments and tolerances, which records can be fetched and how, which approvals need which
roles, and which verifiers in the roster hold them. Do not add verifiers or instruments to the
roster yourself: list them for the owner with what each is needed for.
```

## Dispatched work item (printed by lair queue claim) {#dispatched-work-item-printed-by-lair-queue-claim}

The queue prints the exact prompt for each item with its lease token. Its shape:

```text
Work item <task> in project <project>: <title>. Owner request (verbatim): <request>.
Set LAIR_LEASE to your lease token (it is your identity for this task; do not share it). Run, in
order: lair start <task>; write .lair/tasks/<task>/spec.json; lair spec; wait for spec approval if
the tier needs it; lair prepare; do the work and lair submit evidence for every criterion; lair
verify. Run lair heartbeat at least every 2 hours. Sign-off is by independent verifiers, never by
you. If blocked, lair escalate --reason "...". A refused step prints why: fix the cause, never the
gate.
```
{% endraw %}
