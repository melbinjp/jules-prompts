---
layout: guide
excerpt_separator: ""
title: "Workstation: many projects of any kind, built by agents, trusted without watching them"
description: "Load when agents carry out several projects in parallel, software, physical, service, research, events or business, and their results must be trustworthy without the owner checking each step; when instructions to agents are being skipped; or when setting up a dedicated project workstation. enforcement.md holds the software gates; this file is the domain-neutral system around them."
permalink: /conductor/guidance/workstation.html
kind: guidance
file: "guidance/workstation.md"
source_url: /.well-known/agent-skills/conductor/guidance/workstation.md
toc: [{"id": "the-principle", "title": "The principle"}, {"id": "project-classes-and-adapters", "title": "Project classes and adapters"}, {"id": "evidence-types", "title": "Evidence types"}, {"id": "the-service-and-the-chain", "title": "The service and the chain"}, {"id": "stages", "title": "Stages"}, {"id": "orchestration-across-projects", "title": "Orchestration across projects"}, {"id": "where-it-runs", "title": "Where it runs"}, {"id": "installing-it", "title": "Installing it"}, {"id": "what-it-cannot-guarantee", "title": "What it cannot guarantee"}, {"id": "agent-failure-countermeasures", "title": "Agent failure countermeasures"}]
---
{% raw %}Load when agents carry out several projects in parallel, software, physical, service, research,
events or business, and their results must be trustworthy without the owner checking each step;
when instructions to agents are being skipped; or when setting up a dedicated project workstation.
`enforcement.md` holds the software gates; this file is the domain-neutral system around them. An
instruction an agent can ignore is a request. A check the agent cannot reach is the standard.

## The principle {#the-principle}

- **The workstation tool (`lair`) is the judge, not any one platform.** Its stage machine, evidence records,
  queue, report and watchdog know nothing about git or GitHub. Each project class has a check
  adapter that says which evidence counts and how it is verified. For software, git, CI and GitHub
  are that adapter, one plugin among several.
- **Enforcement lives outside the agent's control:** an admin-owned install, a read-only verifier
  roster, a separate service account that alone holds the task state and its signing key,
  signatures the agent cannot make, a protected branch for software. A rule in a file the agent can
  edit is advice.
- **Deterministic where possible, attested where not.** A command, a reading against a tolerance,
  a file's hash and metadata, a fetched external record are checked by the tool. What cannot be
  checked by a machine is signed by a named verifier in the roster who is not the doer.
- **Separation of doer and verifier.** The doer is whoever holds the task's lease token, issued by
  the queue at claim to an agent listed in the roster; it is not a name the agent types. Doers,
  attesters and their operators never sign the task's spec approval or sign-off.
- **Done is a state, not a claim.** Done means every criterion's evidence verified and the tier's
  independent sign-offs recorded in the chain.

## Project classes and adapters {#project-classes-and-adapters}

The classes are those of `../SKILL.md §1. Classify the project`.

| Class | Adapter | Evidence that counts | Must include |
|---|---|---|---|
| software | git branch, scope, repository verify command, CI re-run, pull request | command, file, document, record, attestation, measurement | a command |
| physical | instruments and their calibration from the roster | measurement, file, document, record, attestation, command | a measurement; a file or an attestation |
| service (service or creative: events, films, documents, training, research, business) | delivery observed and recorded | record, document, file, attestation, measurement, command | a record, document or file; an attestation or document |
| hybrid | each criterion names its class; every named adapter runs | as each class | as each class |

## Evidence types {#evidence-types}

| Type | Verified by | Deterministic |
|---|---|---|
| command | the tool runs it; exit 0; it must have failed at spec time | yes |
| measurement | value within target ± tolerance, unit equal, instrument calibrated on the reading date, reading signed by its reader unless the criterion allows the doer to read it | yes, plus the reader's signature |
| file | stored by SHA-256 when submitted; hash rechecked; required metadata present | yes |
| document | a file plus an approval signed by the named role over the file's hash | hash yes; approval by signature |
| record | a fetch command whose output must match; if the system cannot be fetched, an attestation over the record reference | yes when fetchable |
| attestation | a signed statement equal to the spec's, by a roster verifier holding the role, not the doer; the spec must say why no deterministic check exists | signature only |

Every submission carries its time and is hashed into the verify record. Signatures are Ed25519
over a canonical payload naming the task, criterion, statement, signer, time and the hash of what
is attested. Records fetch only through the named fetchers (`http`, `gh`), with every placeholder
checked against the spec's `ref_patterns`; a shell command is refused. A measurement passes only if
it is within the tolerance less the instrument's uncertainty, from an instrument with a calibration
certificate, read no later than now.

## The service and the chain {#the-service-and-the-chain}

The task state lives in one SQLite store owned by the workstation service account (`lair serve`), not by
the user the agents run as. The CLI is a client; the service checks the lease, the roster
signatures and the owner's signature on queue changes before it appends a record. Every record is
an in-toto statement in a DSSE envelope signed with the service key, whose public half is in the
roster. At verify, sign-off and done the chain is exported to `.lair/tasks/<task>/chain.json`;
`lair verify-pack` checks it anywhere against the owner's roster: envelope signatures, the hash
chain, the spec approval, every sign-off and every re-checkable attestation. A daily anchor
commits the signed latest hashes to a remote the box cannot rewrite, so a rewritten history is
caught.

## Stages {#stages}

`intake → spec → prepare → verify → signoff → done`, one task at a time per project, with two side exits: `rework` (verify or a rejected sign-off back to prepare, with a reason) and `abort` (with a reason, to the owner).

1. **intake**: the claimed queue item: task id, title, the lease holder, the owner's request
   verbatim from the owner-signed item.
2. **spec**: class, tier and acceptance criteria, each mapped to an evidence type the adapter
   accepts (`../templates/workstation-spec.md`). The tier may not be below the queue's tier or the
   owner's policy floor for the class. Command criteria must fail now. At standard and full tier a
   spec approver who is not the doer signs the spec before prepare.
3. **prepare**: the adapter readies the work (software: the task branch); the doer then works and
   submits evidence per criterion.
4. **verify**: the adapter's checks (software: committed tree, protected paths, scope, the
   repository's verify command) and every criterion's evidence. The evidence pack is written with
   its hash.
5. **signoff**: the tier's independent sign-offs over the pack hash: basic and standard one, full
   two with at least one human. None may be a doer, an attester or share their operator. A signed
   rejection sends the task to rework.
6. **done**: the adapter's handover (software: the pull request; others: the handover note,
   `../templates/handover.md`).

## Orchestration across projects {#orchestration-across-projects}

- **One queue for the workstation.** Every project is registered with its class and tier; every work
  item is one request in one project. The queue lives outside every project.
- **Dispatch.** Only the owner's signature registers a project or adds an item. An agent claims
  one item and receives a lease token valid for four hours, renewed with `lair heartbeat`. One item
  per project at a time, four overall. Three expired leases move an item to needs-owner.
- **Status.** `lair report` gives, per project and class: ready, claimed, awaiting sign-off, done,
  needs owner, aborted, broken chain and the rework rate, with the sign-off backlog oldest first. The bootstrap schedules it daily.
- **Sign-off is the scarce resource.** Verifiers see a list of packs awaiting sign-off, each with
  its evidence, not the agent's narration. The owner signs only where the tier or a role needs them.
- **Watchdog.** `lair watchdog` scans every registered project for broken chains, tasks stalled at a
  stage, changes to the verifier roster and anchored hashes missing from the chain. The software adapter adds the GitHub scan of rulesets,
  pinned gates and CODEOWNERS (`../templates/workstation-server.md`).

## Where it runs {#where-it-runs}

Anywhere, the same way: the service on the owner's machine under its own account, in a container,
or on a small hosted server; agents on any machine, including cloud agents, reach it over HTTPS
with their own token. Projects need not be repositories: a folder, a git URL, or a project the
service holds itself. Only the software adapter uses git, GitHub and CI.

## Installing it {#installing-it}

Phase 1: the bootstrap on the workstation host (`../templates/workstation-install.md`), the verifier roster,
and for software the quality-gates repository (`enforcement.md §Phase 1: build the enforcement
repository`). Phase 2: each project adopts it; software repositories by one pull request each
(`../templates/enforcement-rollout.md`). Prompts: `../templates/workstation-kickoff.md`.

## What it cannot guarantee {#what-it-cannot-guarantee}

Read `../templates/workstation-threat-model.md` before relying on it. Above all: an attestation is
only as trustworthy as the verifier who signs it, and the roster is only as trustworthy as the
owner who keeps it.


## Agent failure countermeasures {#agent-failure-countermeasures}

The ten recurring agent failures, from premature done to oversized tasks, are each detected and handled inside the stage machine. See `agent-failures.md` and `../templates/agent-failures-matrix.md`.
{% endraw %}
