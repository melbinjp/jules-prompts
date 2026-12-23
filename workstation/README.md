# lair workstation kit

The conductor files (guidance/workstation.md, guidance/agent-failures.md, templates/workstation-*,
agent-failures-matrix.md, enforcement-*) live in ../conductor; this folder holds the tool and its deployment.

- tool/                 the lair tool (Python + cryptography, hash-locked): `lair serve` service owning a signed
                        SQLite store (DSSE/in-toto records, anchored to a git remote), state machine, hooks,
                        verify-pack and CI evidence check, owner-signed queue with leases, report, watchdog; tests/
- harness/              Claude Code managed settings, Codex and Cursor hooks.json, managed git hooks, roster.example.json
- quality-gates/        reusable gate workflows + gate-evidence, reviewer, watchdog; template repo; rulesets (main-gate, optional merge queue); roster/; contract sync.
                        Phase 1 copies tool/ into quality-gates/workstation (gate-evidence and watchdog use that path).
- bootstrap/            install.sh (Linux, macOS) and install.ps1 (Windows): a hash-locked venv, then the shared
                        installer core (python -m lair.installer service|client); requirements.win-amd64.lock
- deploy/               Dockerfile (service image; test target), docker-compose.yml, lair.example.json
- .devcontainer/        dev container (LAIR_DEV=1) that runs the tests
- ARCHITECTURE-v2.md    the six-layer pipeline (runtime, intent, planning, execution, verification, company) and the v1 cut

Verified on the box (Linux): 163 workstation tests pass (cryptography 43 locally). The no-git end-to-end
tests (a hardware project and an ops project held by the service, over HTTPS with per-role tokens,
uploaded evidence, a file anchor sink) also pass inside the service container, which has no git. The service
container ran as uid 10001 with a read-only root and no capabilities; it was healthy, synced the signed roster,
and refused calls with no token or with a forged agent identity. Platform units are rendered and parsed for
systemd, launchd and Windows Task Scheduler. All workflow YAML parses with no `${{ }}` inside `run:`.
Library checks pass on a merged copy.
Windows 11 (Python 3.13.7, cryptography 45.0.5): all 163 tests pass and the library checks pass in this repository.
Not verified: macOS and Windows hosts themselves (units, account creation, ACLs, the locked installs;
the macOS lock has no Intel cryptography wheel), any GitHub run, Codex hooks on Windows, the reviewer step.

Changes from engineer 3's review: CHANGES-review.md. Portability and non-repo projects: CHANGES-portable.md.


ocumented formats; library checks pass on a
merged copy; all YAML/JSON parses; bootstrap parses in PowerShell 7.4 and its -DryRun runs (on Linux with faked paths).
Not verified: anything on Windows itself, any GitHub run, Codex hooks on Windows, the reviewer harness step.


## Agent failure countermeasures

`tool/lair/countermeasures.py` handles ten agent failures (T1–T10). Each has a deterministic detector wired into core, the software adapter, hooks, the queue and the CLI (`lair resume`, `lair escalate --reason`, `lair hook <agent> context` for SessionStart). Tests: `tool/tests/test_countermeasures.py`. Docs: `conductor/guidance/agent-failures.md` and `conductor/templates/agent-failures-matrix.md`.
