<!-- quality-gates:contract:begin v1 (synced from quality-gates; edit there, not here) -->
## Quality contract (tier: {{TIER}})

The merge gate is `.github/workflows/gates.yml`. It is the standard; this text explains it.

- **Verify before you report:** `{{VERIFY_COMMAND}}`. Report its real exit code and output.
- **Done means:** the gate is green on your pull request, the change has a test that you saw
  fail before your fix, and the PR template's checklist is filled with evidence, not ticks.
- **Every item ends as** verified, failed, not verified (say why), not applicable (with the
  decision) or exception (who authorised it, scope, expiry). End with the count.
- **Never:** `continue-on-error`, `|| true`, a skipped or deleted-to-pass test, a lowered
  coverage floor, a disabled lint rule, or editing this block or `gates.yml`. The gate fails
  on them. Ask the owner instead.
- **Secrets:** never in code, logs or commits. Use `.env` (ignored) and `.env.example` (names
  only). A leaked value is rotated, not just deleted.
- **Dependencies:** add only with a reason in the PR; pin via the lockfile; no new dependency
  with a known high or critical advisory.
- **Scope:** one issue, one pull request. Unrelated fixes go in their own pull request.
- **Unknowns:** an unreproduced bug is not fixed; a doc path or command you did not run is
  marked not verified.
- **Review:** an agent's pull request is merged after review by someone other than its author.
- **Project rules:** below this block. Deep guidance: the conductor
  (`conductor/SKILL.md`, `guidance/software.md`).
<!-- quality-gates:contract:end -->
