---
layout: guide
excerpt_separator: ""
title: "Threat model and residual risk"
description: "What the workstation guarantees, what it does not, and how each gap is narrowed. Guarantee means: holds even if the doer tries to get around it, as long as the doer cannot act as an administrator of the service host or as the service account."
permalink: /conductor/templates/workstation-threat-model.html
kind: template
file: "templates/workstation-threat-model.md"
source_url: /.well-known/agent-skills/conductor/templates/workstation-threat-model.md
toc: [{"id": "holds", "title": "Holds"}, {"id": "does-not-hold-and-the-mitigation", "title": "Does not hold, and the mitigation"}]
---
{% raw %}What the workstation guarantees, what it does not, and how each gap is narrowed
(`../guidance/workstation.md §What it cannot guarantee`). Guarantee means: holds even if the doer
tries to get around it, as long as the doer cannot act as an administrator of the service host or
as the service account. The service may run on the agents' own machine (as a separate account), in a
container, or on a remote host that agents on any machine reach over HTTPS.

## Holds {#holds}

- **The doer cannot write the state.** The store and the service key belong to the workstation service
  account; agents reach it only through the service, which checks a lease, a roster signature or
  the owner's signature for each operation.
- **No forged or edited history.** Every record is a DSSE envelope signed by the service key and
  hash-chained; `lair verify-pack`, the watchdog and CI check both. The daily anchor puts the signed
  latest hashes on a remote, so a rewritten chain is caught even by someone holding the key, back
  to the last anchor.
- **Remote callers prove who they are.** Off loopback the service speaks only TLS; each client
  holds its own token (stored hashed, expiring, revocable) bound to one name and role, optionally
  with a client certificate (mTLS). A token never replaces an operation's own proof: an agent token
  can claim only as itself, a verifier token can submit only its own signatures, and only the
  owner's key signs queue changes. A remote caller cannot point the service at a path.
- **The roster is the owner's signed file, not machine state.** The service loads it from the
  quality-gates repository at a pinned ref and refuses it unless a pinned owner key signed it; CI
  checks the same signature.
- **The doer is who the queue says.** Only the holder of the lease token for that task can act as
  doer; the token is issued at claim to a roster agent and expires.
- **The task cannot lower its own bar.** The tier comes from the owner-signed queue item and the
  owner's policy floor; the spec is approved by a non-doer at standard and full tier; protected
  paths come from the base commit.
- **No self-verification**: doers, attesters and anyone sharing their operator cannot sign the
  spec approval or a sign-off; readings and attestations need a roster verifier with the role.
- **No done without** every criterion verified and the tier's sign-offs over this pack's hash, and
  CI re-checks every signature against the roster from the pinned quality-gates commit.
- **No injection from evidence**: records are fetched only by named fetchers with validated,
  URL-quoted placeholders; workflow inputs reach shells only through environment variables.

## Does not hold, and the mitigation {#does-not-hold-and-the-mitigation}

| Gap | Why | Mitigation |
|---|---|---|
| An attestation is only as trustworthy as its verifier | a signature proves who signed, not that they looked | named verifiers with owner-chosen roles; full tier needs a human; spot-check attested items; prefer a deterministic type |
| Doer and verifier collude, or one person under two names | the tool sees identities | owner-managed read-only roster with an operator per identity; watchdog flags roster changes |
| A verifier key is compromised | whoever holds a key can sign | keys stay with their verifier, never on the workstation host; revoke by removing the key; packs record the roster hash, re-check affected tasks by hand (no re-flag tool yet) |
| The service key is compromised | it signs every record | it lives only in the service account's folder; anchors bound the damage to the last anchor; rotate the key and re-anchor |
| Verify commands run as the service account | they could read the service key | recorded in each pack as `runner: same-account`; spec commands are approved by a non-doer; a separate runner account is future work |
| Spec commands run through a shell | the command is the spec | the spec is approved by a non-doer before it runs |
| An administrator or the owner | can change anything on the workstation host and, for software, rulesets | the watchdog reports roster and ruleset changes; the anchor remote is outside the box |
| A client token leaks (a cloud agent's environment, a log) | whoever holds it can call as that agent | it still needs that task's lease and cannot sign; tokens expire (30 days by default) and are revoked by name; issue one per agent and per environment; use mTLS where the client can hold a certificate |
| The service host or container is compromised | its owner controls the store and the key | run it on a host the agents cannot administer; the container runs as an unprivileged user with a read-only root, no capabilities and a separate data volume; anchors to a sink outside that host bound the damage |
| The anchor sink is on the same host | a local file can be rewritten with the store | point `file:` sinks at replicated or write-once storage, or add a git sink; at least one sink must be outside the service host |
| TLS is terminated by a proxy | the proxy sees tokens | keep proxy and service on one trusted host, or use mTLS end to end |
| Another local process squats the service port or pipe | loopback is open to every local user | the service starts at boot before agents; a squatter cannot sign with the service key, so its records fail verify-pack and CI |
| Timestamps are the service clock | the workstation service sets record times | readings carry the signer's time; anchors timestamp externally; RFC 3161 can be added |
| A file proves what it shows, not where or when | photos can be staged or reused | required metadata and an inspector attestation; reuse and EXIF checks are not built yet |
| Weak criteria pass | a check can test too little | commands must fail first and on the merge base; policy sets minimum criteria and maximum tolerances |
| Local hooks are bypassable | Codex and Cursor hook files are user-writable; patterns can be evaded | hooks are advisory; the chain, signatures and server-side checks do not depend on them |
| Codex hooks on Windows | not verified to run | run Codex in WSL or treat it as unhooked |
| Requirement misread | evidence proves the spec, not the intent | the owner's verbatim request is in the chain; the spec approver and verifiers check against it |

Every rollout record lists which of these apply to the project and what was done about them.
{% endraw %}
