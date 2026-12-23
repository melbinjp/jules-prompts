---
layout: guide
excerpt_separator: ""
title: "Kickoff task prompts"
description: "Paste one into the agent as the task."
permalink: /conductor/templates/enforcement-kickoff.html
kind: template
file: "templates/enforcement-kickoff.md"
source_url: /.well-known/agent-skills/conductor/templates/enforcement-kickoff.md
toc: [{"id": "phase-1-task", "title": "Phase 1 task"}, {"id": "phase-2-task-one-per-repository", "title": "Phase 2 task (one per repository)"}]
---
{% raw %}Paste one into the agent as the task. Each assumes the conductor is installed and the repository
has the library's standing AGENTS.md fragment (`../guidance/enforcement.md`).

## Phase 1 task {#phase-1-task}

```text
Build the quality-gates repository from conductor/guidance/enforcement.md, Phase 1.
Copy the files in conductor/templates/enforcement-gates.md, enforcement-contract.md,
enforcement-template-repo.md and enforcement-ruleset.md exactly; adapt only the owner name,
pinned versions and the docproof commit. Add fixtures/: one planted-defect fixture per required
job per stack (node, python, static) and one clean fixture each, with expect.json.
Done when: scripts/run_fixtures.py reports every fixture with its expected verdict in CI, the
fixtures workflow has been seen red by breaking one gate step and green after restoring it (link
both runs), and sync_contract.py --check exits 1 on a drifted copy and 0 after --write.
Do not apply rulesets or push to other repositories. Report every item as verified, failed, not
verified, not applicable or exception, and end with the count.
```

## Phase 2 task (one per repository) {#phase-2-task-one-per-repository}

```text
Adopt quality-gates v1 in <REPOSITORY> at tier <TIER>, following
conductor/templates/enforcement-rollout.md §Each pull request. One pull request, branch
gates/adopt-v1, nothing outside the listed files. First record the real build, test and lint
commands from the lockfile and existing workflows. Show the gate red with one planted defect per
required job (link the run), revert, then show it green on the real code (link the run). Where
existing code fails a job, stop and list the failures with file and line; do not lower a floor,
skip a test or disable a rule. Report every job as verified, failed, not verified, not
applicable or exception, and end with the count.
```
{% endraw %}
