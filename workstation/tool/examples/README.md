# Worked examples, one per project class

Each folder holds the spec; `tests/test_examples.py` drives each one through the CLI from intake to
done, with the roster's verifiers signing what the doer cannot. Physical and service run against a
real `lair serve` process; software runs in dev mode (LAIR_DEV=1, in-process).

| Class | Example | Evidence that counts | Who signs |
|---|---|---|---|
| software | add(a, b) | command (red before, green after, re-run in CI) | reviewer bot (standard: 1) |
| physical | wall shelf | two calibrated readings signed by the inspector, a photo with time and place, an inspector attestation for hidden fixings | inspector for readings; one sign-off |
| service | client workshop | booking record fetched from the export, door count, feedback document approveCommands for the physical example (the owner Melbin, the doer agent-1, the inspector Asha, the
reviewer bot):

```text
# owner, with the owner key (kept off the lair)
lair queue register hall C:\Projects\hall --tier standard --class physical --signer melbin --key melbin.key
lair queue add hall 1 --title "Hall shelf" --request "<owner's words>" --signer melbin --key melbin.key
# agent-1
lair queue claim --agent agent-1          # prints the work prompt and the lease token
set LAIR_LEASE=<token>
lair start hall-1                         # then write .lair/tasks/hall-1/spec.json
lair spec
# a spec approver who is not the doer
lair payload --kind spec | lair sign ... ; lair approve --kind spec --signer reviewer-bot --at ... --signature ...
lair prepare
lair submit photo --file shelf.jpg --json '{"metadata":{"taken_at":"2026-10-16T12:00:00Z","location":"hall"}}'
lair submit level --json '{"value":0.4,"unit":"mm/m","instrument":"level-01","read_at":"...","attestation":{...}}'
lair verify                               # writes the pack and .lair/tasks/hall-1/chain.json
# a verifier who is not a doer or attester: lair approve --kind signoff ..., or lair reject --reason ...
lair signoff && lair done
lair verify-pack .lair/tasks/hall-1/chain.json --roster roster.json   # anywhere, with the owner's roster
```

A rejected sign-off sends the task to `rework`; `lair rework --reason` and `lair abort --reason` are
the doer's own exits.
