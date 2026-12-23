# Engineer 3's review: what changed

## P0 (in the review's order)
1. Shell injection. evidence.py: record fetch is now a named fetcher (`http` https-only, `gh` argv), every
   placeholder needs a `ref_patterns` regex, values are URL-quoted, and shell strings are refused.
   Workflows: every `${{ }}` in a `run:` moved to `env:` (gate-evidence, watchdog, reviewer, gate-python,
   gate-node, gate-static, contract-drift).
2. `lair verify-pack` (pack.py) checks DSSE signatures, the chain, the spec approval, sign-offs and
   attestations against the roster. gate-evidence runs it with the roster from the pinned quality-gates
   commit, then ci-verify.
3. merge_group silent-pass. Evidence runs on merge_group, derives the PR, and fails if it cannot.
4. Separate service identity. `lair serve` runs as lair-svc. The SQLite store uses BEGIN IMMEDIATE.
   Records are in-toto statements in DSSE envelopes signed with Ed25519. The latest hashes are anchored
   by a signed commit and tag on a git remote, and check() catches a rewritten history.
5. Doer identity is the lease token from claim, for roster agents only, bound to the task.
6. Tier comes from the owner-signed queue item, with a roster policy floor per class.
7. Spec approval needs a non-doer spec-approver at the policy's tiers.

## P1
- Leases: 4-hour lease, heartbeat, and three expiries move the item to needs-owner.
- Rework and abort stages, plus a signed reject.
- Calibration: uncertainty guard band, a certificate is required, strict dates, no future readings.
- Roster and home paths are fixed (HKLM or /etc). Environment variables are ignored unless LAIR_DEV=1.
- roster.example.json has an operator on every verifier and agent, plus service, policy and instruments.

## Cuts
- Hook bypass patterns cut to 5. Hooks are advisory.
- Merge queue moved to optional-merge-queue.json.
- One approval system: lair sign-off. The GitHub review count is 0, and the watchdog no longer checks
  code-owner review.
- The work stage is gone.
- build/, egg-info, __pycache__ and .pytest_cache are deleted. Added .gitignore.
- pyproject now lists lair.adapters.
