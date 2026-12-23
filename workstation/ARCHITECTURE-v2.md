# Architecture v2: from a bare LLM to a running venture

The lair kit today is the trust layer: it decides when work is really done. v2 places that layer in
a full pipeline that takes an idea to a running venture, for any kind of work. This document maps
the current code to six layers, names the gaps, and proposes a v1 cut that is adoption-first.

```
 owner (chat)                                                                 evidence, sign-offs
     |                                                                               ^
 [2 Intent capture] -> signed brief -> [3 Planning] -> work graph -> [4 Execution] -> [5 Verification]
     ^                                                                  |                 |
     +------------------------- [6 Company layer: roles as agents, venture gates] <------+
                     all of it runs on [1 Agent runtime] around any bare LLM
```

## The six layers

### 1. Agent runtime: a bare LLM becomes a self-managing agent
It wraps any model API in a loop with:
- state and memory taken from the signed chain, not from the context window;
- planning against its assigned task;
- tool use through a small set of adapters (shell, files, HTTP, the lair client);
- a checkpoint after every step;
- the countermeasures (T1 to T10);
- escalation as a legitimate result.

The runtime is the same whether the model is local, hosted, or a cloud agent such as Jules.

**Code today:**
- `countermeasures.py`: checkpoint and rehydrate (T2), thrashing detection (T6), escalate (T8), and the done-claim, scope, weakening and size checks.
- `hooks.py`: gates for Claude Code, Codex and Cursor.
- `queue.dispatch_prompt`: the task prompt an agent receives.

**Gap:**
- There is no loop of our own. lair relies on a vendor harness (Claude Code, Codex, Cursor) and only adds hooks.
- There is no model adapter, tool registry or memory store beyond the chain and RESUME.md.

### 2. Intent capture: complete clarity before any build
A structured elicitation turns a wish into an approved brief. It covers:
- the goal, in the words of the people the work is for;
- stakeholders, constraints, risks and alternatives considered;
- non-goals, open questions and assumptions;
- acceptance criteria, each with an evidence type.

The interviewer agent keeps asking until no question is open. Then it shows the brief, and the owner signs it. The build starts only from a signed brief with no open questions.

**Code today:**
- The owner-signed queue item records the request verbatim.
- The spec carries acceptance criteria mapped to evidence types; `policy.py` sets floors.
- A non-doer must approve the spec.
- The conductor's spec template.

**Gap:**
- No elicitation flow or brief schema (stakeholders, risks, alternatives, non-goals, open questions).
- No "complete" check, i.e. a rule that refuses a brief with an open question or a criterion without evidence.
- No brief-to-spec derivation.

### 3. Planning: the brief becomes a work graph
The planner breaks the brief into small tasks. Each task carries:
- its criteria and dependencies;
- a project class (software, physical, service, hybrid);
- a size limit (T10 already sets one: 8 criteria, 15 paths, 400 lines).

The graph is signed with the brief. Changing the graph is itself a task that needs approval.

**Code today:**
- `queue.py` holds flat items: priority, one task per project at a time, a global parallelism limit.
- The T10 size checks.

**Gap:**
- No dependencies between items, no graph, no planner agent.
- No link from a task back to its brief criteria, so we can't prove that the tasks together cover the brief.

### 4. Autonomous execution: agents finish the job without deleting anything
Agents claim tasks and do the work. When something goes wrong they recover on their own:
- they retry with a different strategy;
- they research the problem;
- they try an alternative approach within the approved plan.

They escalate only when truly blocked. Escalation needs a reason, and the reason goes to the owner queue.

**No-deletion invariant, enforced:**
- **State:** the store is append-only. Records, submissions and approvals are never removed; a correction is a new record. This already holds for the chain. v2 extends it to submissions, which are replaced today (`INSERT OR REPLACE`), and to approvals.
- **Deliverables:** a delete becomes an archive move. Hooks deny `rm`, `del`, `Remove-Item`, `git rm`, `git clean`, `git push --force`, branch deletion and file-tool deletes in project folders. Instead they offer `lair archive <path>`, which moves the file to `.lair/archive/<UTC>/<path>` and records the move in the chain.
- **Server side:** the software adapter refuses a verify whose diff deletes a tracked file unless the spec lists it under `archive` (moved, not deleted). The ruleset already blocks branch deletion and force pushes.
- **Protected paths** (gates, roster, contracts, `.lair/`) can't be edited by the doer at all (existing `DEFAULT_PROTECTED`).
- **Evidence blobs** are content-addressed and never garbage-collected while a chain refers to them.

**Code today:**
- Lease, heartbeat, rework and abort.
- Thrashing detection with auto-escalation.
- Bypass-pattern denial in hooks; protected paths.
- Append-only signed chain; content-addressed blobs.

**Gap:**
- No retry or strategy policy, and no research tool.
- No archive command, no delete-to-archive hooks, no deletion check in verify, and submissions are replaceable.

### 5. Verification and evidence: what exists today
This layer is built, and it is domain-neutral:
- **Core and storage:** the stage machine and the signed SQLite store owned by a separate service identity. Records are DSSE/in-toto envelopes, anchored to any sink.
- **Separation of duties:** doer identity by lease; the four-eyes rule on sign-offs; the tier floor; non-doer spec approval.
- **Adapters:** software, physical, service and hybrid.
- **Evidence checks:** guard-banded measurements, named fetchers for external records, and attestation re-checks.
- **Outside checks:** `lair verify-pack` anywhere; CI re-verification for software.
- **Operations:** the queue and report, and the watchdog.
- **Deployment:** runs on Linux, macOS, Windows, in a container, or on a hosted server with HTTPS tokens and mTLS.

**Gap:** the sign-off ceremony is heavy for low-risk work. See the v1 cut.

### 6. Company layer: roles as agents, a venture with its own gates
These roles run as agents on the same runtime:
- CEO/product: owns the brief and its priorities;
- engineering;
- operations;
- finance: budget, spend and revenue records;
- legal and compliance: contracts, licences, data protection;
- go-to-market: positioning, launch, sales.

A role is a roster identity with an operator and its own permissions. The venture moves through stage gates, each a lair task with criteria and sign-offs:
- idea;
- validated problem;
- MVP;
- first customer;
- repeatable revenue;
- operating company.

Money and legal commitments are irreversible actions. They always need a human sign-off.

**Code today:**
- Project classes and roles in the roster.
- The policy floors.
- The tiers; full tier needs a human sign-off.

**Gap:**
- No role-agent definitions, no venture gate templates, no budget or spend ledger.
- No legal or compliance adapter, and no cross-project portfolio view beyond `lair report`.

## The v1 cut: adoption first

The product reviewer's advice sets the bar:
- adoption before completeness;
- under 30 seconds of owner time per task;
- a chat-native front door;
- minimal ceremony by default.

So v1 ships these:

1. **A chat front door (layers 2 and 6, thin).**
   - The owner writes in the chat they already use. An intake agent turns the message into a brief with the open questions listed and asks them in the same chat.
   - The owner approves with one reply, which the front door turns into the owner signature. The key sits in the front door's secure store or on a hardware key, never with the agents.
   - Target: about 10 seconds to approve a brief, and about 10 seconds to accept a result.
2. **Minimal ceremony by default (layer 5).**
   - The default tier is `basic`: one independent sign-off, which can be the reviewer bot, plus deterministic evidence. No spec approval at basic.
   - `standard` and `full` turn on per project, or automatically for irreversible actions: money, legal, deletion, production changes.
   - The owner sees exceptions only: escalations, failed checks, and sign-offs that need a human.
3. **Intent capture as a checklist, not a framework (layer 2).**
   - The brief schema (goal, stakeholders, constraints, risks, alternatives, non-goals, open questions, criteria) plus one rule: no build while `open_questions` is non-empty or a criterion has no evidence type.
   - The spec is derived from the brief, so the owner approves the brief, not the spec.
4. **A dependency-aware queue (layer 3).** Items gain `depends_on` and a `brief_criteria` link. The planner is one agent prompt plus a coverage check that every brief criterion maps to at least one task.
5. **No-deletion invariant (layer 4).** The archive command, delete-to-archive hooks, the verify-time deletion check, and append-only submissions and approvals. These are small, testable, and high value.
6. **Runtime: use the vendor harnesses, wrap the rest (layer 1).** v1 does not build its own agent loop. Claude Code, Codex, Cursor and Jules are the runtimes, and lair supplies state, countermeasures and gates through hooks and the remote client. A minimal own loop, for bare model APIs, is v2.
7. **Deferred to v2:**
   - role agents beyond product and engineering;
   - venture gate templates;
   - a finance ledger and a legal adapter;
   - research tools;
   - the agent's own loop and model adapters.

### Measures of success for v1
- Median owner time per task: under 30 seconds, measured from chat events.
- Percent of tasks done without owner intervention.
- Rework rate (already in `lair report`).
- Escalations that turned out to be truly blocked.
- Zero deletions outside the archive.
