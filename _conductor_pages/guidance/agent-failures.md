---
layout: guide
excerpt_separator: ""
title: "Agent failure countermeasures"
description: "Agents fail in the same ten ways on every project. Prompts don't fix them, because the agent controls whether it follows a prompt. Each failure below has a detector that runs outside the agent, a countermeasure, and a fixed place in the stage machine."
permalink: /conductor/guidance/agent-failures.html
kind: guidance
file: "guidance/agent-failures.md"
source_url: /.well-known/agent-skills/conductor/guidance/agent-failures.md
toc: [{"id": "rules", "title": "Rules"}, {"id": "the-ten", "title": "The ten"}, {"id": "limits-of-this-approach", "title": "Limits of this approach"}]
---
{% raw %}Agents fail in the same ten ways on every project. Prompts don't fix them, because the agent controls whether it follows a prompt. Each failure below has a detector that runs outside the agent, a countermeasure, and a fixed place in the stage machine. The full matrix, with tests, is in `../templates/agent-failures-matrix.md`. The stage machine itself is in `workstation.md`.

## Rules {#rules}

1. **Detect from artefacts, not from what the agent says.** Diffs, the state chain, the file system and signatures are the sources. The agent's message is checked only to catch a claim of "done" that has no evidence behind it.
2. **Every detector is deterministic.** It uses a regex, a parse, a hash or a count, so it can be tested and cannot be argued with.
3. **Block with a next step.** Every refusal tells the agent what to do instead: run verify, escalate, or split the task.
4. **Escalating is a legitimate result.** Stopping with a written reason (`lair escalate --reason`) is always allowed and goes to the owner queue. Silent stopping is not.
5. **Context comes from the chain, not from memory.** After any session start or compaction, the agent gets a resume brief built from the state chain. It never has to remember its progress.

## The ten {#the-ten}

| # | Failure | Hook point | Response |
|---|---|---|---|
| T1 | Claims done too early | Stop hook | Blocks until the stage has passed verify |
| T2 | Loses context or compaction | Every transition, SessionStart | RESUME.md checkpoint, brief injected |
| T3 | Skips steps | PreToolUse edit | No edits to deliverables before prepare or after verify, except in rework |
| T4 | Fakes or weakens tests | Software pre_verify | Refuses unless `test_changes_reason`, shown to signers |
| T5 | Drifts out of scope | Software pre_verify | Refuses files outside spec scope |
| T6 | Thrashes on one fix | verify failure | Third identical failure, or a return to an earlier tree, auto-escalates |
| T7 | Invents APIs or files | Software pre_verify | Refuses unresolvable imports and unparseable code |
| T8 | Gives up silently | Stop hook, queue | Only escalation with a reason ends a task early; item goes to needs-owner |
| T9 | Reviews its own work favourably | Evidence, spec approval and sign-off | Signer may not be a doer or attester, or share their operator |
| T10 | Takes on oversized tasks | spec, pre_verify | Over 8 criteria / 15 paths / 400 lines / 20 files: split the task |

## Limits of this approach {#limits-of-this-approach}

- T1 relies on wording. An agent that stops without claiming anything still hits the generic Stop block.
- T4 catches the common patterns: deleted test files, skips, assertions that cannot fail, and fewer assertions overall. It does not catch an assertion that was quietly changed to expect the wrong value. A command criterion that must fail before the change, plus the CI re-run, covers part of that gap.
- T7 checks Python modules and relative JS imports. Attribute-level APIs, such as a function that does not exist on a real module, are caught only by running the tests.
- T9 depends on the roster recording an `operator` for each verifier and agent. Two agents run by the same person count as one operator only if the roster says so.
- The limits are defaults in `LIMITS`. Change them per installation, not per task.
{% endraw %}
