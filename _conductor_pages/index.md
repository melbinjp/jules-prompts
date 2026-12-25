---
layout: guide
excerpt_separator: ""
title: "Conductor: deliver any project, with evidence"
description: "One progressive entry point for delivering any project (software, physical, service, or hybrid) from idea or existing build to accepted handover, with evidence and accountable verification."
permalink: /conductor/
kind: skill
file: "SKILL.md"
source_url: /.well-known/agent-skills/conductor/SKILL.md
toc: [{"id": "how-to-use-this", "title": "How to use this"}, {"id": "1-classify-the-project", "title": "1. Classify the project"}, {"id": "2-the-control-loop", "title": "2. The control loop"}, {"id": "3-work-records", "title": "3. Work records"}, {"id": "4-procedures-and-evidence", "title": "4. Procedures and evidence"}, {"id": "5-readiness-blocking-and-resumption", "title": "5. Readiness, blocking and resumption"}, {"id": "6-gates-verification-and-validation", "title": "6. Gates: verification and validation"}, {"id": "7-changes", "title": "7. Changes"}, {"id": "8-authority-budget-and-confidentiality", "title": "8. Authority, budget and confidentiality"}, {"id": "9-closure-and-handover", "title": "9. Closure and handover"}, {"id": "10-reporting", "title": "10. Reporting"}, {"id": "guidance-to-load", "title": "Guidance to load"}]
---
{% raw %}Start here for any project in any state. This entry point defines the control loop and tells you
which focused guidance to load next. Never load the whole library upfront, and never follow a
single guidance file as a substitute for this loop.

## How to use this {#how-to-use-this}

- **Load progressively:** Read this file, classify the project (§1), then open only the
  `guidance/` files and sections the current work needs using each file's `Section index`.
- **Harness- and service-agnostic:** Nothing here depends on a particular agent, harness or
  hosted service. Substitute the project's own local or offline equivalent for any PR, CI,
  tracker, registry or web lookup. Never leak confidential material (`guidance/confidentiality.md`).
- **Clear roles:** The *owner* sets purpose and approves what only they can; each work item has a
  *responsible* actor, an *acceptor*, and a *verifier* who is not its author. Ongoing systems have
  a named *operator*.
- **Ordinary practice, fixed floors:** Use standard methods (WBS, dependencies, RAID, ADRs, change
  control, verification/validation) in the tools the project already has. When current tools or
  habits fall short of a minimum, keep the minimum and change the means
  (`guidance/quality.md §The floor and the means`).
- **Stay within the law and the terms of every service used.**

## 1. Classify the project {#1-classify-the-project}

Record these nine facts in the project's records from observed evidence, and update them when
reality changes:

1. **Output:** software, physical, service/creative, or hybrid (naming each part).
2. **Starting state (from evidence, never a README claim):** nothing/single word, idea, existing
   build, live and failing, or stalled/drifting.
3. **Scale and uncertainty:** deliverables, parties, lead times, money at stake, and unknowns
   (`guidance/planning.md`).
4. **Finite, ongoing or mixed:** what closes at handover vs. what keeps operating, with each
   continuing duty's literal mode: manual, assisted or autonomous (`guidance/operations.md`).
5. **Confidentiality:** if anything must not leave, load `guidance/confidentiality.md` before any
   search, remote call or tool send.
6. **Authority and budget:** what the owner decides, delegated limits, and budgets in money, time
   and model use (§8).
7. **Operator of the work:** person, agent in a working harness, agent needing a harness, multiple
   agents, or unattended build (`guidance/autonomy.md` for the last three).
8. **Actions on the physical world:** anything moved, heated, dispensed, spent or sent
   (`guidance/physical.md`).
9. **Vision, plan and floors:** who it serves, how it earns when it must earn, the plan actions
   come from, and the minimum for every applicable aspect, plus what the record still misses,
   post-start checkpoints and how the result is used (`guidance/product.md §The vision, the plan
   and the business`, `guidance/quality.md §The floor and the means`).

- **Existing project:** Record what exists, what actually runs, and unjustified inherited choices
  before changing anything, then enter §2.
- **Nothing, a single word, or an untested idea:** Use `guidance/product.md §Starting from nothing
  or a single word` and `guidance/product.md §Pressure-testing the idea before building` before
  committing build effort.
- **Multi-project workspace:** Keep each project's objective, authority, records and acceptance
  separate; name the primary project and state what it loses by waiting. Never silently merge
  authorities, copy private runtime data into source, or restart parked work without approval.

## 2. The control loop {#2-the-control-loop}

Work through these responsibilities and revisit any of them when evidence changes:

1. **Objective and acceptance:** measurable change in the world and pass/fail acceptance
   (`guidance/product.md`).
2. **Deliverables and work:** break down only far enough to choose and verify the next action
   (`guidance/planning.md`).
3. **Ownership:** named responsible actor, acceptor, and area owners
   (`guidance/product.md §Areas and owners`).
4. **Dependencies and resources:** order, people, parts, access, money, and sourced time limits
   (`guidance/planning.md §Time limits` — unsourced dates fail the check).
5. **Execute within authority:** take one ready package (§5), run its procedure (§4) and gates
   (§6), record evidence (§3), and stay inside limits (§8).
6. **Verify and validate:** confirm requirements are met and intended use works for real people
   and operators (§6).
7. **Handle changes:** requests, new evidence, and reopened decisions (§7).
8. **Hand over or close** (§9).

- **Interrupts:** Harm to people or data comes first (`guidance/operations.md §Incidents: restore
  first`). Reopened decisions go to `guidance/decisions.md`; exhausted budgets pause with state
  recorded (§8).
- **Entry point:** Whole-project work starts at the first unmet responsibility and requires a
  written vision, plan, minima, missing-record check (`guidance/product.md §What the record still
  misses`), post-start checkpoints (`guidance/product.md §Checkpoints after the work has started`),
  and intended-use minima (`guidance/product.md §How the result is used`) before batches start.
  Bounded fixes enter at readiness (§5) without contradicting the vision or dropping any floor.
- **Coverage and challenge:** Reconcile actual code, interfaces, data, permissions, indirect
  outputs and continuing duties before picking methods; record exclusions with reasons. Challenge
  consequential proposals (including your own) with evidence before commitment
  (`guidance/quality.md §Challenging recommendations and existing methods`,
  `guidance/decisions.md §Options`). Use proven defaults for commodity plumbing, but scan frontier
  state-of-the-art options beyond mainstream stacks for core differentiating capability
  (`guidance/decisions.md §Proven tools first`).

## 3. Work records {#3-work-records}

- **One authoritative store in the project's existing tool** (issue tracker, board, sheet or plain
  files; never invent prefixed ID schemes or build a custom tracker).
- **Each work item holds** its deliverable, owner, acceptance criteria, state, dependencies,
  constraints, and verification evidence when done. Every change links to its work item and proof.
- **Views are views:** boards, reports and a short rewritten state note (`templates/state.md` only
  as a fallback) summarize the records; never edit an export as a second plan.
- **Single settled core:** Record current requirements, accepted decisions (`templates/adr.md`),
  precedence rules, standing limits, risks/assumptions and handover notes in the project's docs.
  Keep repeated material facts in one source and mark superseded records historical.
- **Takeover readiness:** Anyone qualified (human or agent) can inspect measured state, options,
  costs and procedures without working in the dark. Do not build a dashboard just for status.

## 4. Procedures and evidence {#4-procedures-and-evidence}

- **Reproducible procedures:** Every stage (command, inspection, rehearsal, acceptance) is written
  so another responsible person or agent can repeat it.
- **Verbatim evidence:** Capture the actual command or inspection, version, environment, exit code
  and output. Plans, checklists, orders and acknowledgements are never completed outcomes.
- **Checks must be able to fail:** Verify by observed effect, not absence of error
  (`guidance/software.md §Automations that report their own failure`).
- **Operating model:** Record who performs, who approves, and fallback for each procedure.
  Irreversible actions always require exact approval or explicit scoped standing authority (§8).

## 5. Readiness, blocking and resumption {#5-readiness-blocking-and-resumption}

- **Ready before starting:** Prerequisites met with evidence, resources available, acceptance
  written, existing state recorded (§1), and action authorised.
- **When blocked:** Record what waits on whom/what since when, update the forecast
  (`guidance/planning.md §Critical path and resources`), set a latest decision date before fixed
  deadlines, and take independent ready work or an alternative route
  (`guidance/product.md §Alternative routes`).
- **On resumption (new session or agent):** (1) inspect real artifacts and live external state
  first; (2) verify whether uncertain external or physical actions already ran before retrying
  (`guidance/physical.md §Commands and observed outcomes`); (3) keep standing limits unchanged;
  (4) refresh the state note and take the next ready item.

## 6. Gates: verification and validation {#6-gates-verification-and-validation}

- **Three parts to every gate:** concrete acceptance condition, evidence on actual output/version/
  environment, and a named accountable verifier.
- **Keep safeguards intact:** Never silently weaken checks; mark `not applicable` with a reason
  and `exception` with authorizer, scope and expiry (neither counts as a pass).
- **Verification and validation:** Both are required — meets requirements AND works for real users
  and operators.
- **Proven checks, independent review:** Every gate or test must have been seen to fail on the
  defect it guards. The author never approves their own work; use a fresh-context blind reviewer
  (and different model family for security/architecture/release when available,
  `guidance/quality.md §Reviewing work`).
- **Revalidate after the last change:** Re-walk touched journeys and re-run gates from cold for
  releases and handovers. A failed gate means fix or reroute, never a lower floor.

## 7. Changes {#7-changes}

- Trace every change to the objective, a requirement or an accepted decision; translate vague
  requests before acting (`guidance/product.md §Requests, however they are worded`).
- Measure before and after; find root cause before editing. Match evidence depth to reversal cost
  (`guidance/decisions.md`).
- Never silently contradict an accepted decision — reopen it with evidence first. Challenge
  inefficient methods empirically while respecting reopening authority.
- Carry changes through every affected layer and delete replaced paths
  (`guidance/software.md §Complete changes, nothing detached`). Route scope, resource, date or
  acceptance shifts through change control (`guidance/planning.md §Change control`).

## 8. Authority, budget and confidentiality {#8-authority-budget-and-confidentiality}

- **Briefing and limits:** Establish owner decisions, delegated bounds, standing limits, budgets
  and confidentiality upfront (`guidance/autonomy.md §Briefing: ask once`). Act inside limits;
  escalate once with full decision facts outside them.
- **Real side effects:** Before running existing code or hardware, inspect what it reads, writes,
  sends or moves. Isolate tests/baselines to scratch targets; live operating runs require explicit
  scoped authority.
- **Irreversible actions and plan:** State the plan before acting. Spending, sending to people,
  publishing, deleting records or acting near people require exact approval or written scoped
  standing authority.
- **Budgets and confidentiality:** Warn at 80% spend; pause cleanly with state recorded when
  exhausted. Load `guidance/confidentiality.md` before anything leaves on confidential work.

## 9. Closure and handover {#9-closure-and-handover}

- **Finite closure:** Close when accepted with evidence, obligations settled, materials archived
  for the owner (not an agent), and lessons recorded. Do all unblocked closure work immediately
  and list remaining external waits with owner and date.
- **Ongoing handover:** Transfer to a named operator using `templates/handover.md` with
  responsibilities, budget, procedures, review triggers, contacts and rotated access; then
  `guidance/operations.md` governs.
- **Continuity:** Closing a project preserves the owner's broader goal; pausing preserves security
  updates, backups and user data. Records alone must let anyone pick up the project.

## 10. Reporting {#10-reporting}

- End every item as *verified*, *failed*, *not verified* (with reason), *not applicable* (with
  decision), or *exception* (with authorizer/scope/expiry). Never count the last two as passes.
- Lead with one sentence stating whether the work does what it claims, then list what could not
  be checked and why before details.
- Give one row per promised item with verbatim evidence; separate workflow handling from delivery;
  state only present truth; end with exact counts (e.g., `14 verified, 2 failed, 3 not verified,
  2 not applicable of 21 items.`).

## Guidance to load {#guidance-to-load}

Load only what §1 and the current work need; check each large file's `Section index` first.

| When | Load |
|---|---|
| Always: objective, pressure-testing before building (`§Pressure-testing the idea before building`), vision/business (`§The vision, the plan and the business`), missing-record checks, checkpoints, measures and reach | `guidance/product.md` |
| Always: at least `§Choosing methods by need`, `§Time limits` and `§Work records in the project's tool`; rest for dependencies, schedules, risks or change control | `guidance/planning.md` |
| Any costly-to-reverse or material choice (tool, supplier, platform, architecture, route) | `guidance/decisions.md` |
| Any screen, CLI, API, notification, document or physical control people or agents meet | `guidance/design.md` |
| Setting or checking the quality bar, `§The floor and the means`, or reviewing work | `guidance/quality.md` |
| Any software in the output or work (build, tests, CI, security, architecture, migrations) | `guidance/software.md` |
| Enforcing one quality/security bar across repositories or agents from Commit 0 | `guidance/enforcement.md` |
| Parallel agent builds or dedicated project workstation setup | `guidance/workstation.md` |
| Agent drift, premature completion, weakened tests, self-review or over-scoping | `guidance/agent-failures.md` |
| Physical products, hardware, installations or actions on the world | `guidance/physical.md` |
| Service, event or creative delivery | `guidance/service.md` |
| Continuing operations, incidents, backups, SLOs or periodic review | `guidance/operations.md` |
| Harness setup, unattended runs or multi-agent routing | `guidance/autonomy.md` |
| Anything confidential that must not leave | `guidance/confidentiality.md` |

Templates: `templates/adr.md`, `templates/handover.md`, `templates/state.md`; enforcement:
`templates/enforcement-gates.md`, `templates/enforcement-contract.md`,
`templates/enforcement-template-repo.md`, `templates/enforcement-ruleset.md`,
`templates/enforcement-rollout.md`, `templates/enforcement-kickoff.md`; workstation:
`templates/workstation-spec.md`, `templates/workstation-install.md`,
`templates/workstation-server.md`, `templates/workstation-threat-model.md`,
`templates/workstation-kickoff.md`; agent failures: `templates/agent-failures-matrix.md`.
{% endraw %}
