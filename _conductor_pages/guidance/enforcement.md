---
layout: guide
excerpt_separator: ""
title: "Enforcement: making the standard run on every project without repeating it"
description: "Load when the same quality and security bar must hold across many projects built by agents, when standing instructions are being ignored, or when an owner is repeating the same rules per project."
permalink: /conductor/guidance/enforcement.html
kind: guidance
file: "guidance/enforcement.md"
source_url: /.well-known/agent-skills/conductor/guidance/enforcement.md
toc: [{"id": "the-principle", "title": "The principle"}, {"id": "tiers", "title": "Tiers"}, {"id": "phase-1-build-the-enforcement-repository", "title": "Phase 1: build the enforcement repository"}, {"id": "phase-2-roll-out-per-project", "title": "Phase 2: roll out per project"}, {"id": "beyond-the-gate", "title": "Beyond the gate"}]
---
{% raw %}Load when the same quality and security bar must hold across many projects built by agents, when
standing instructions are being ignored, or when an owner is repeating the same rules per project.
The bar itself is in `quality.md` and `software.md`; this file is how it is enforced. Instructions
an agent may skip are a request. A required check that blocks the merge is the standard.

## The principle {#the-principle}

- **Put each rule where it cannot be skipped.** Check, in order: a required CI gate, a pre-commit
  hook, a template the project starts from, a short per-repository contract, a reviewer. Prose in
  a skill comes last. A rule that a machine can check goes in the gate, not in the prompt.
- **One source, synced copies.** The gates, the contract and the template live in one
  `quality-gates` repository. Projects call or receive them; nobody edits a copy by hand. A copy
  that drifted is a finding, reported by the sync run.
- **A gate nobody has seen fail is a claim** (`software.md §Pipelines that can fail`). Every gate
  is adopted with a red run on a planted defect, then a green run on the fix, both linked.
- **No silent exits.** No `continue-on-error`, `|| true`, `|| exit 0`, `if: always()` on a
  verdict step, or a pipe whose exit code is not the tool's. The gate checks its own callers for
  these (`../templates/enforcement-gates.md §Self-check`).
- **Tiers, not exemptions.** Each repository is assigned a tier in one table; a lower tier is a
  recorded decision with its owner, not an omission (`quality.md §The floor and the means`).
- **Deterministic checks run on commit 0.** Bootstrap every new repository with the starter
  template or repository bootstrapper so quality gates run from the first commit. Start Stage 1
  at `basic` or `standard` and upgrade to `full` for Stage 2
  (`planning.md §Staged delivery: one thing working first`).

## Tiers {#tiers}

| Tier | For | Required jobs |
|---|---|---|
| `full` | Stage 2 production hardening; anything people use, earns, or holds data | secrets, lint, typecheck, tests with coverage floor, build, dependency audit, code scanning, dead-code and duplicate check, docs check |
| `standard` | Stage 1 working slices, public tools and libraries not yet earning | full minus coverage floor and dead-code check |
| `basic` | Stage 1 prototypes, experiments, archives, personal scripts | secrets, lint |

A repository moves up a tier when graduating to Stage 2 or by an owner decision, never down
without an owner decision.

## Phase 1: build the enforcement repository {#phase-1-build-the-enforcement-repository}

Done in one repository, `quality-gates`, as one reviewable change set
(`../templates/enforcement-kickoff.md §Phase 1 task`).

1. **Reusable workflows** for node, python and static sites, each taking `tier` and
   `coverage-floor` (`../templates/enforcement-gates.md`).
2. **The per-repository contract**, about 30 lines, rendered into each repository's `AGENTS.md`
   between markers, and the sync script and workflow that keep it in step
   (`../templates/enforcement-contract.md`).
3. **The template repository contents**: caller workflow, PR template with the definition of done,
   Dependabot, pre-commit, SECURITY.md, `.env.example`, QUALITY.md
   (`../templates/enforcement-template-repo.md`).
4. **The ruleset** that makes the gate required on the default branch
   (`../templates/enforcement-ruleset.md`).
5. **Proof**: a `fixtures/` directory in `quality-gates` with one planted-defect repository per
   stack; the CI of `quality-gates` itself runs each gate against them and requires red. The
   defects: a leaked test key, a lint error, a type error, a failing test, coverage under the
   floor, a vulnerable pinned dependency, an orphan module, a duplicate class member, a README path
   that does not exist, and a caller with `continue-on-error`.

Phase 1 is not done until every fixture defect turns its job red and the clean fixture is green,
with run links in the record. Applying the ruleset is the owner's action or needs their scoped
authority.

## Phase 2: roll out per project {#phase-2-roll-out-per-project}

One pull request per repository, in the order and tiers of `../templates/enforcement-rollout.md`.
Each pull request:

1. Records the repository's starting state from what runs (`../SKILL.md §1. Classify the project`):
   its real build, test and lint commands from the lockfile and existing workflows.
2. Adds the caller workflow, the contract block, Dependabot and pre-commit; nothing else.
3. Shows the gate fail: a throwaway commit on the branch plants one defect per required job, the run
   is red on each, the commit is reverted. Link the red run.
4. Shows the gate pass on the real code. Where the existing code fails a job, fix it in a separate
   pull request first, or record an `exception` with owner, scope and expiry
   (the Reporting section of the library's standing AGENTS.md fragment). Never lower a floor to pass.
5. Reports each job as verified, failed, not verified, not applicable or exception, with the count.
6. After merge, the owner applies or extends the ruleset to include the repository.

## Beyond the gate {#beyond-the-gate}

- **Small tasks.** One issue, one pull request, acceptance written as a check the gate or a test
  can run. A task with several goals is split before work starts (`software.md §Scoping a vague
  issue`).
- **An independent reviewer** on every agent pull request, loading only `software.md §Reviewing an
  agent's change` and `software.md §Security of agent-written code`, never the author's session.
- **Watch the gate itself.** A monthly scheduled run of the fixtures confirms each job still goes
  red; a job that went green on a fixture is an incident.
{% endraw %}
