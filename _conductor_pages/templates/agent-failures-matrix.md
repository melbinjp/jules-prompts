---
layout: guide
excerpt_separator: ""
title: "Agent failure matrix"
description: "Background is in ../guidance/agent-failures.md. Code: workstation/lair/countermeasures.py. Tests: workstation/tests/test_countermeasures.py."
permalink: /conductor/templates/agent-failures-matrix.html
kind: template
file: "templates/agent-failures-matrix.md"
source_url: /.well-known/agent-skills/conductor/templates/agent-failures-matrix.md
toc: [{"id": "installation-checklist", "title": "Installation checklist"}]
---
{% raw %}Background is in `../guidance/agent-failures.md`. Code: workstation/lair/countermeasures.py. Tests: workstation/tests/test_countermeasures.py.

| # | Detector (function) | Signal | Countermeasure | Hook point | Test |
|---|---|---|---|---|---|
| T1 | claim_without_evidence | Regex for done/finished/complete/tests pass in last_assistant_message while stage is before verify | Stop is blocked: "run lair verify" | hooks.stop | test_t1_* |
| T2 | rehydrate, checkpoint | State chain, evidence status, last failure | RESUME.md written on every append; brief injected at SessionStart (startup, resume, clear, compact); lair resume | core._append, lair hook context | test_t2_* |
| T3 | edit_before_work | Edit to a non-spec file in intake or spec, or any edit after verify (prepare and rework allow edits) | PreToolUse deny | hooks.check_edit | test_t3_* |
| T4 | test_weakening | Deleted test file, added skip, assertion that cannot fail, fewer assertions | Verify refused unless spec.test_changes_reason; findings go into evidence for signers | software.pre_verify | test_t4_* |
| T5 | out_of_scope | Changed path not matching spec.scope.paths | Verify refused | software.pre_verify | test_t5_* |
| T6 | record_failure, thrashing | Same normalised failure 3 times, or a return to a previously failed tree | Auto-escalate; agent told to stop | core.verify | test_t6_* |
| T7 | unresolved_references | Python import not findable (ast plus find_spec); relative JS import missing; file does not parse | Verify refused | software.pre_verify | test_t7_* |
| T8 | escalate, escalated | ESCALATED.json with a reason of 20+ characters | Stop allowed; the service sets the queue item to needs-owner | hooks.stop, countermeasures.escalate, lair escalate | test_t8_* |
| T9 | not_independent | signer is a doer or attester, or shares a roster operator | Attestation, spec approval and sign-off rejected | evidence.check_attest, core.check_approval | test_t9_* |
| T10 | oversized_spec, oversized_diff | More than 8 criteria / 15 paths; more than 400 lines / 20 files | Spec or verify refused: split the task | core.spec, software.pre_verify | test_t10_* |

## Installation checklist {#installation-checklist}

- [ ] Roster gives every verifier and agent an operator field
- [ ] SessionStart hook installed (Claude managed settings, Codex hooks)
- [ ] LIMITS reviewed for this installation
- [ ] Owner queue checked daily for needs-owner items
{% endraw %}
