The owner's roster as everything reads it: public keys only (service, owner, verifiers), agents with
their operators, instruments and policy, plus `roster.json.dsse`, the owner's signature over it
(`lair roster sign roster/roster.json --key <owner key> --signer <owner>`).

- The service loads it from this repository at a pinned ref (`roster.source`, `roster.ref`,
  `roster.owner_keys` in its config) and refuses it unless the signature verifies.
- `gate-evidence.yml` checks out this repository at the pinned commit and runs
  `lair verify-pack --roster ... --owner-key "$LAIR_OWNER_KEY"`, never a copy inside the pull request.

No machine holds its own roster: change it here, re-sign, and the service re-syncs.
