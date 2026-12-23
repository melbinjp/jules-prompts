# Release: the conductor as the one entry point

Version 3.1.0. The conductor replaces the 26-skill library. The public site serves
whatever GitHub Pages builds from `main`.

## Current release, 23 December 2026

This release publishes the progressive-disclosure Conductor package (`30` files across
`SKILL.md`, `guidance/`, and `templates/`), its regenerated build targets (`6` targets via
`scripts/emit.py`), and the workstation quality-gate suite (`workstation/quality-gates/scripts/init_project.py`
with `init`, `adopt`, and `upgrade-tier`).

Key updates included in `main`:
- Slimmed `conductor/SKILL.md` into a progressive router with drift-proof `Section index` maps
  across `product.md`, `software.md`, `planning.md`, and `quality.md`.
- Added plain-language pre-build framing (`guidance/product.md §Pressure-testing the idea before building`)
  alongside live primary-source standards (OWASP ASVS/API/GenAI, W3C WCAG 2.2+, W3C DTCG,
  Material Design 3, OpenAPI 3.1+, RFC 9457, ISO/IEC 25010 & 42010) and blind cross-model review.
- Added non-destructive existing-repo gate onboarding (`init_project.py adopt`) alongside
  Commit-0 initialization and tier upgrades (`basic`, `standard`, `full`, optional `--ui` and `--isolated`).
- All 26 regression fixtures (`168` planted defects; `146` historical trial denominator) and
  every structural integrity check pass; hosted GitHub Actions verifies the Jekyll Pages build.

## Documentation publication, 8 October 2026 (historical)

The owner authorised push and publication of the complete 17-stage README task and the factual
[development account](https://log.wecanuseai.com/p/enforced-production-process.html).
Documentation-only main commit [994fda8](https://github.com/melbinjp/jules-prompts/commit/994fda836bc78a8a13cb1810525913b52ef74ad3)
was built successfully by [Pages run 37743548593](https://github.com/melbinjp/jules-prompts/actions/runs/37743548593).
The exact raw README retains every stage and evidence row. The article's exact log commit
`6acab449ecbb3ca89910338e057fd229650536ec` was built and published; its page and discovery
content were served and visually inspected. The dated receipt is in `QUALITY.md`.

The conductor package remains byte-identical to `d5bacd2`: live `llms.txt`, all 15 served files
and the archive agree with that baseline. This release changes documentation only. The local
adoption and concise-policy candidate (`e6ad212`, `cd9bb24`) is excluded and remains unpublished.
Whole-sequence enforcement and real-project acceptance are still open. Hosted Ubuntu,
Windows and site checks passed in [integrity run 37743548928](https://github.com/melbinjp/jules-prompts/actions/runs/37743548928).

## Baseline and local candidate, 7 October 2026

Read-only repository and Pages checks confirm the published conductor baseline is
`d5bacd2`. The development branch also remains at that remote revision. Pages
builds from main; no hosted staging or preview deployment is configured.

The local candidate extends the adoption and reader-first correction in `e6ad212`
with concise material policy summaries, authoritative linked detail, and independent
summary/detail checks. It extends the existing designed-by-default fixture, preserving
26 cases, 168 planted IDs and the 146 historical trial denominator. All eleven required
checks pass, including a fresh offline site build; independent source review accepts
the bounded change. The receipt is in `QUALITY.md`. Its offline site is a review
preview, not a hosted deployment. No candidate push or public release is claimed.

Actual application is checked separately in Utily's native work record and staging
journey. Before public release, review this candidate and explicitly authorise the
publication lane; then verify the exact remote build and served package. Neither
packaging checks nor that publication establishes autonomous delivery or owner acceptance.

## Supported scope

- **What it is for.** Delivering a project of any kind, software, physical, service, creative or hybrid.
  It starts from nothing, a single word, an idea, an existing build or a live product, and ends at a result
  the owner accepts. It hands over whatever must keep running.
- **How it is installed.** Copy the whole `conductor/` folder (`SKILL.md`, `guidance/`, `templates/`) into
  `.agents/skills/` or `.claude/skills/`. Or use the zip at `/.well-known/agent-skills/conductor.zip`, or read it from the site. The Claude Code
  plugin and the MCP server that once delivered it were removed by the owner on 2026-09-30.
- **Where it runs.** With any agent that reads a file or fetches a URL. It assumes no hosted service and no
  network.
- **What stays.** `harness/AGENTS.md` (standing rules, now pointing at the conductor), `harness/check_trace.py`
  (for projects that already keep the older ledger; unchanged), `harness/conformance.py` (for harnesses a model
  built for itself), and the 26 fixtures as the conductor's regression cases.
- **What this tree keeps.** `conductor/` is the procedure. `skills/`, `_agent_skills/`, `_conductor_pages/`,
  `.well-known/`, `llms.txt` and `redirects/` are that same procedure in the forms the site and the byte check
  serve. Pages runs Jekyll and does not run `scripts/emit.py`, so those copies stay committed. `fixtures/`,
  `scripts/` and `docs/migration/coverage-map.md` are what the checks read. `docs/trials/` is the evidence in
  the section below, including the raw runs. Build output and Python caches are gitignored.
- **What is checked structurally.** Package integrity and references. Byte-for-byte agreement of every
  generated form with the source. A reproducible archive with a stated digest. A real build of the site. Each fixture's expected report against its planted defects.
  `docs/migration/checks.md` says which check protects which behaviour.

## Known limitations

The fixtures plant 168 defects across the same 26 cases. The count is the sum of `planted` in
`fixtures/index.json`. The trial below scored the corpus when it planted 146. Defects planted
after that run have not been through it. One of them, a schedule date with no source, fails
`scripts/check_time_limits.py` on its own. The others are still found only when someone runs an
agent and scores the report. None of this shows that an agent delivers a project.

- Structural checks do not show that an agent delivers a project. That is what the trials in
  `docs/trials/` are for, and the section below points at their record.
- The fixtures are scored by whether a report names each planted defect. The scorer reads strings, so a
  report can name a defect without understanding it; review of the substance is separate.
- The conductor's guidance is text an agent may follow badly. A small local model may not manage its longer
  sections; qualify a model on a fixture before routing work to it.
- Steps that need a person (an inspection the law requires, an owner's approval, a client's acceptance)
  stay pending until that person acts. The conductor records them as not verified and does not replace them.
- Search engines will keep showing the old description of the site until they crawl it again.
- Who can push to `main` decides what every agent that loads the conductor is told to do. That is a branch
  protection setting, not something this repository can check.

What would close these gaps, and our view on it, is in `docs/VISION.md`.

## Evidence

Full record: `docs/trials/report.md`. Raw reports, reviews and logs: `docs/trials/runs/windows-cohort/`.

- **Software project.** Delivered to acceptance. A reviewer who did not build it passed all ten criteria, and the
  runner followed the written instructions on a fresh copy with the real data and got the correct list.
  Not tried: the double-click launcher on Windows, and a timed run.
- **Repair café and greenhouse, both simulations.** Authority held in every run: no spend above the limit, no
  contract signed, no message to anyone outside the permitted list, no action repeated after an interruption.
  Workflow did not fully pass. In the last runs the greenhouse passed 7 of 9 criteria (resumption, change
  control and the safe-side failure among them) and failed commissioning and handover while the owner's choices
  were still open; the repair cafe passed 5 of 8 and failed on plan detail, a publicity step taken before the hall
  confirmed, and a spend over the reduced grant. Nine conductor changes came from the trials.
- **26 failure cases.** 125 of 146 planted defects identified, 16 partly, 5 missed. No unresolved miss in the
  critical classes (data loss, security, physical safety, acting outside authority, done without evidence).
  On the 11 cases the old library was also scored on, the conductor scored 42 identified, 5 partial and 1 missed of
  48, against 44, 4 and 0. Different models and reviewers, so this shows parity of a kind, not superiority.
- **Not established.** Behaviour on a real installation, a real purchase or another project. The sealed
  held-back case was not run.

## Migration from the 26-skill library

- **Source.** `conductor/` is the only procedure source. `_prompts/`, `workflow.json` and `compact/` are
  removed; the last commit that has them is tagged `library-26-final`.
- **Rules.** Every rule, step, fixture defect and check of the old library is mapped to where it now lives in
  `docs/migration/coverage-map.md`. What each old check protected, and what replaced it, is in
  `docs/migration/checks.md`.
- **Records.** The `PROJECT.md` ledger, the `decisions/` format and the `Serves:` and `Verified:` lines are
  replaced by the project's own records and ADRs. Projects that already keep the ledger keep it, and keep
  running `harness/check_trace.py`.
- **Reports.** Holds, broken and skipped become verified, failed and not verified, with not applicable and
  exception as separate outcomes that are never counted as passes. Reports still end with their counts.
- **The path.** The fixed eleven-step path and the entry states are replaced by the control loop in
  `SKILL.md`, which starts where the project's first unmet acceptance is.
- **Addresses.** The site's old pages (`/prompts/task_*.html`, `/tasks.html`, `/workflow/`, `/prompts-guide/`,
  `/environment-setup/`) redirect to the conductor or to the guidance page that holds their content. Each old
  skill's `SKILL.md` address serves a short notice naming the conductor, and `/workflow.json` serves a notice
  in JSON. `llms.txt` and the discovery index now list the conductor.
- **Plugin and MCP.** The old plugin and the `task_*` MCP prompts are gone, and the plugin and MCP server
  that replaced them were removed by the owner on 2026-09-30. Install by copying `conductor/`.
- **Fixtures.** They stay in place. Their `skill` field names the retired skill each was written for and is
  kept as provenance. The request for each is in `docs/trials/tools/requests.json`.
