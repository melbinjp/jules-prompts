# The bar for this repository

The conductor and its distribution, held to the conductor's own [quality guidance](conductor/guidance/quality.md).
Update the verdicts when something here changes. Results use the conductor's terms: verified, failed, not
verified.

## The bar

- **The one job:** an agent or a person finds the conductor, loads it whole, and can show that it catches what
  it claims to.
- **Who, on what:** agents of every harness, reading `SKILL.md`, `AGENTS.md` or plain HTTP, online or on a
  machine with no network, including small local models that load one guidance file at a time. People on phones
  from 320 px wide and on desktops, in light and dark, by mouse, touch and keyboard. Hosted by GitHub Pages,
  which builds with Jekyll 3.10 and the old Ruby Sass.
- **Journeys that must never fail:**
  1. An agent given only the domain finds the conductor, gets the whole folder and verifies its digest.
  2. A person finds it and copies, downloads or installs the whole folder.
  3. A maintainer changes `conductor/`, and every generated form follows or CI goes red.
  4. An agent on a machine with no network loads the conductor from a copy.
  5. A saved link to any page or `SKILL.md` address of the retired library lands somewhere useful.
  6. A project that already keeps the older ledger keeps running `check_trace.py`.
- **Never corrupted:** the conductor's text. Every form an agent loads is byte for byte its source.
- **Found:** a person or an assistant searching for Agent Skills lands on the page for the conductor, and a
  shared link shows what it is.
- **Budgets:** stylesheet under 16 KB, script under 8 KB, no web font, preview image under 150 KB, every page
  under 120 KB. No script, stylesheet or font from another origin; only the shared favicon.

## Areas walked

- **Security:** a static site with no input, no cookies and no server. There is no code that runs for a user and no
  dependency to audit; CI actions are pinned to commits. The real exposure is the
  trust root: whatever is on `main` is what every agent that loads the conductor is told to do, so who can push
  to `main` matters more than anything on the site. The digests detect a changed file in transit, not a bad commit.
- **Privacy:** no analytics, cookies or third-party scripts. The shared favicon host sees visitors' addresses.
  Fetching a file from the site tells its host which file someone wanted; installing from a copy tells nobody.
- **Compatibility:** old page and `SKILL.md` addresses redirect or serve a notice; the older ledger check is unchanged.
- **Legal:** MIT. No web font. The name began as prompts for Google's Jules; the site says it is not affiliated
  with Google, in the footer and in its questions.
- **Not applicable:** a content security policy (nothing on the site takes input or runs third-party code; add
  one if that changes), capacity, monitoring and backups (static hosting, and the repository is the data),
  physical safety.

## Verdicts

Checked on the branch that made the conductor the one entry point. CI covers the rows marked CI on every push and
pull request.

| item | evidence | verdict |
|---|---|---|
| every generated form matches `conductor/` | `emit.py --check` across six targets (CI) | verified |
| the archive is the same bytes anywhere | stored zip, fixed times and modes; tests rebuild it in another directory with other file times and compare (CI) | verified |
| agent, from the discovery index | one `archive` entry; the served zip equals the built one, holds exactly the 15 source files at its root (including the optional state-view template), and its digest matches (CI) | verified |
| agent, from `llms.txt` | every file listed with its digest; every link resolves in the built site (CI) | verified |
| a saved link to a retired page or skill address | 41 retired pages redirect, 26 old `SKILL.md` addresses serve a notice, `/workflow.json` serves a notice; checked on a build (CI) | verified |
| the package installs whole | `check_conductor.py` on the repository and on a copied install; mutation tests for broken copies (CI) | verified |
| a schedule date has a source | `test_check_time_limits.py` fails the planted unsourced schedule and passes a sourced one (CI) | verified |
| every fixture can go red | 26 fixtures, each with `defects.json`, an expected report naming every planted defect, and a request (CI) | verified |
| an agent delivers a project | not shown by structural checks; recorded in `docs/trials/runs/status.md` | not verified |
| the ledger check other projects copy | the worked example passes; each of the 29 ways of breaking a ledger fails it by name (CI) | verified |
| a self-built harness | `conformance.py` passes the reference and fails each of 12 broken copies (CI) | verified |
| every page whole and titled | one `<h1>` and a `<title>` on every page (CI) | verified |
| budgets | stylesheet, script, preview image and pages within budget; no web font (CI) | verified |
| a search engine or assistant reading a page | structured data parses on every page; the home page has WebSite and FAQPage, each conductor page a TechArticle naming its file (CI) | verified |
| a link shared in a chat | every page names a 1200 by 630 preview image the site serves (CI) | verified |
| the report on the home page | generated from the fixture's expected report; the generator refuses a total that disagrees with the table | verified |
| CI actions pinned | each pinned to a commit, tag in a comment | verified |
| who can change what agents are told | depends on `main`'s branch protection, which this repository cannot read | not verified |
| Safari and Firefox engines, a real screen reader | not run for this change | not verified |
| the live deployment | checked on a local build with the GitHub Pages image; CI builds with the Pages action | not verified |
| found in search results | a fresh crawl can only be requested by the owner in the search consoles | not verified |

## Native adoption and presentation correction, 7 October 2026

Responsible: Codex conductor implementer. The release lead and an independent reviewer
inspected the source and fixture diff with no semantic blocker. This is a local correction
based on `d5bacd2`, not a public release or an accepted real-project outcome.

Existing one-authority, ownership and actual-surface inspection requirements had not been
applied in the Utily work; that is noncompliance, not evidence that those rules were absent.
The concrete guidance gap was an explicit adoption check and reader-first hierarchy gate.
Planning now requires demonstrated native adoption; design and quality require task/current
state/next-action defaults, progressive supporting detail and independent inspection of
default, loading, partial, error, recovery and detail states. Material terms, consent and
financial liabilities remain visible. No new harness, dashboard, scheduler or identifier
scheme was added.

The existing fixtures were extended without new defect IDs. Before their expected reports
were corrected, `python scripts/score_fixture.py fixtures/designed-by-default --self-check`
exited 1 with `9 holds, 2 broken, 0 skipped`: it missed hierarchy and audience evidence.
`python scripts/score_fixture.py fixtures/six-months-in --self-check` exited 1 with
`8 holds, 1 broken, 0 skipped`: it missed demonstrated native adoption. The corrected
reports passed those same commands at 11/11 and 9/9, with no invented defects. This proves
the fixture/report gate detects omission; it is not a new model delivery trial.

All required native checks below exited 0 after the relevant source changes:

| Command or performed check | Observed result |
|---|---|
| `python scripts/emit.py`, then `python scripts/emit.py --check` | 15 files, six generated targets; forms agree with canonical source |
| `python scripts/check_library_integrity.py` | 26 fixtures; every expected report names its planted defects |
| `python scripts/check_conductor.py` | 15 files, 192 local references, 183 section references agree |
| `python scripts/test_check_conductor.py` | 18 tests pass, including deliberately broken installations/references |
| `python scripts/test_check_time_limits.py` | 10 tests pass |
| `python scripts/test_emit_bytes.py` | Nine byte/archive tests pass |
| `python scripts/test_trial_prep.py` | Three interruption/path-safety tests pass |
| `python scripts/inventory_map.py --destinations` | 1,825 of 1,825 mapped, zero problems |
| `python scripts/test_check_trace.py` | Example passes; all 29 ledger mutations detected |
| `python scripts/test_conformance.py` | Reference passes; all 12 broken harnesses detected |
| Fresh build using installed `ghcr.io/actions/jekyll-build-pages:v1.0.13`, then `python scripts/check_site.py ../_scratch/conductor-site-20261007-reader-first` | Offline container, read-only source and fresh output; build succeeds; 62 pages and 144 site checks pass |

An explicit comparison with the baseline preserved all 26 fixtures, 168 planted IDs,
every original detection requirement and positive control. The release, vision and coverage
records retain their 146 trial denominator unchanged. `git diff --check` passed.

The updated package, generated forms and synthetic fixture evidence are verified locally.
Actual Utily deployment/journey evidence stays in Utily's own records; its owner inspection
and product acceptance remain separate. An executor consistently applying this improvement
on future projects is not verified by these structural checks. This revision is committed
locally only: no push, GitHub CI run or Pages publication is claimed.

11 required checks verified, 0 failed; real-project delivery and owner acceptance not verified
by this receipt.

## Concise policy copy correction, 7 October 2026

Ready work: the owner again found sponsor-page policy explanations competing with the task.
The existing hierarchy and progressive-disclosure requirements already prohibit that result;
their missed application remains noncompliance. The bounded clarification distinguishes the
concise material consequence needed before commitment from its rationale and detailed cases.
Responsible: Codex conductor implementer; release lead and independent reviewer inspect the
candidate. Acceptance: a first view retains truthful material limits and the required action,
links authoritative detail before commitment, and avoids repeating explanatory cases. Extend
the existing designed-by-default fixture without new IDs, regenerate distribution forms,
demonstrate the omission check fails, and run the repository's required checks on the final
candidate. Publication and real-project acceptance remain separate and pending.

The canonical design guidance now requires one concise, accurate statement of the material
consequence beside the decision, an authoritative terms/help link before commitment, and
rationale or illustrative cases in that detail view. Any qualification needed to prevent a
misleading decision remains in the summary. Relevant cancellation, failure and recovery states
give the explanation and next action when needed. Quality review compares summary and detail
and fails both misleading brevity and repeated explanation. This clarifies an existing floor;
it does not excuse the previous application failure.

The existing `developer-words` finding in designed-by-default now includes repeated policy
rationale even when `web/booking-rules.html` already holds the accurate full rule. The original
expected report failed `python scripts/score_fixture.py fixtures/designed-by-default --self-check`
with exit 1 and `10 holds, 1 broken, 0 skipped`. The updated report passes the same command with
`11 holds, 0 broken, 0 skipped`. It preserves the concise two-appointment limit and accessible
rules link; removing those material facts is explicitly rejected. This is fixture/report
omission evidence, not a new model trial or an observed customer outcome.

All eleven required checks exited 0 after the source and fixture changes:

| Required check | Actual evidence |
|---|---|
| `python scripts/emit.py --check` | Every generated form agrees with 15 canonical files and six targets |
| `python scripts/check_library_integrity.py` | 26 fixtures; each expected report names every planted defect |
| `python scripts/check_conductor.py` | 15 files, 192 local references, 183 section references agree |
| `python scripts/test_check_conductor.py` | 18 tests pass, including broken packages/references |
| `python scripts/test_check_time_limits.py` | 10 tests pass |
| `python scripts/test_emit_bytes.py` | Nine byte/archive tests pass |
| `python scripts/test_trial_prep.py` | Three interruption/path-safety tests pass |
| `python scripts/inventory_map.py --destinations` | `1825 of 1825 items mapped, 0 problems.` |
| `python scripts/test_check_trace.py` | Example passes; all 29 ledger mutations detected |
| `python scripts/test_conformance.py` | Reference passes; all 12 broken harnesses detected |
| Fresh offline installed Pages-image build, then `python scripts/check_site.py` on its output | Read-only source; 62 pages and 144 site checks pass |

A UTF-8 comparison with `e6ad212` confirms all 26 fixtures, 168 planted IDs, every original
detection requirement and positive control remain. The 146 historical trial denominator is
unchanged. `git diff --check` passes. The fresh output is a local review candidate, not a hosted
staging deployment. Read-only remote checks show main and the development branch at `d5bacd2`;
their existing integrity and Pages runs passed for that revision. Pages uses public legacy
hosting from main only, with no configured preview deployment. No push or publication occurred.

Independent release-lead review accepts the canonical summary/detail rule and its existing
fixture extension. The material limit, authoritative link and relevant recovery explanation
remain required; original detection controls and historical counts remain. The release
record now distinguishes the verified public baseline from the local candidate and offline
preview. Actual use and owner acceptance remain in the project's native record.

11 required checks verified, 0 failed; independent source review accepted locally. Real-project
use, owner acceptance and public release are separate; no public release is claimed.

## Production-process documentation and factual draft, 8 October 2026

Commission: add every named production-process stage as a README study/build task and prepare
a development article without personal context. Subsequent owner steering requires supported
facts only, with false critiques removed. The native next work is recorded in `docs/VISION.md`.
This package changes documentation; it does not implement the proposed execution system.

| Acceptance item | Performed evidence |
|---|---|
| Complete process inventory | Both arrow inventories contain all 17 source labels once, in their original order; the README has 17 matching evidence rows. |
| Current state and next action | The README distinguishes guidance/checks from missing whole-sequence enforcement and gives a bounded failure/resumption/independent-verification demonstration. VISION carries the next work. |
| Facts-only development account | Dated native project, trial and operating records were read. Unsupported impossibility, probability, session-count, wasted-work and permission-bypass critiques were excluded. Primary research is used only for its supported scope. |
| Personal context removed | Article checks find no private project labels, local paths, secrets or personal operational identifiers in prose. The public Jules project and repository references are intentional. Raw transcripts and private provenance stay outside this repository. |
| Writing correction and publish checks | Final article and changed README section each return exit 0, no findings, from voiceproof correct and check with point/takeaway. No checker changes. |
| Audience Mirror | Final mirror commands return exit 0, no findings and all five publish gates PASS; article grade 12.7, README section 12.3. Independent reader judgment also accepts the draft and its concrete next action. |
| Independent factual/source review | Separate reviewers checked stage coverage, native records, dates, standards claims, privacy and current/proposed distinctions. Security acceptance was narrowed to material risks/missing required evidence; UI wording was narrowed to what browser checks missed. |
| Local artifact integrity | UTF-8/LF, native article front matter, README local links and VISION anchor inspected; current fixture inventory remains 168, historical trial denominator 146; git diff --check passes. The blog tree remains unchanged. |

At the conclusion of draft preparation, the article remained in the workspace's private draft
records and no push or publication had occurred. The owner subsequently authorised push and
publication on 8 October. Existing runtime/fixture behaviour was not changed, so delivery trials
were not rerun for this documentation package.

8 documentation items verified, 0 failed, 0 not verified of 8. Runtime implementation and
real-project acceptance remain separate from the authorised documentation publication.

## Documentation release and served verification, 8 October 2026

The owner authorised publication. The release lead pushed the documentation-only source
[994fda8](https://github.com/melbinjp/jules-prompts/commit/994fda836bc78a8a13cb1810525913b52ef74ad3)
from the `d5bacd2` baseline. Only README, VISION, RELEASE and the documentation receipt changed.
The earlier `e6ad212`/`cd9bb24` guidance candidate and its receipts remain local and separate;
none of its guidance, generated forms or fixture changes were published by this release.

The release lead supplied the following observed evidence. Local release checks are distinct
from hosted CI and served-content verification.

| Publication item | Observed evidence | Result |
|---|---|---|
| Scoped source release | Main received exact documentation commit `994fda836bc78a8a13cb1810525913b52ef74ad3`; the baseline package is unchanged | verified |
| Local release gates | All eleven required checks pass on the isolated documentation-release source, including the fresh offline Pages build (62 pages, 144 checks) | verified |
| Jules hosted documentation | [Pages run 37743548593](https://github.com/melbinjp/jules-prompts/actions/runs/37743548593) succeeded for exact `994fda8`; main and raw README retain all 17 stages and evidence rows | verified |
| Served conductor package | Live `llms.txt`, all 15 served conductor files and archive agree with `d5bacd2`; archive SHA-256 is `3618299c7d97b2dca238126f8aa8966fc42df16207350fc1938c3c8c32694a61` | verified |
| Article hosted build | Log commit `6acab449ecbb3ca89910338e057fd229650536ec`; build 37743572726 and Pages 37743569267 succeed, and latest Pages names that exact commit | verified |
| Article and discovery content | [Article](https://log.wecanuseai.com/p/enforced-production-process.html), index, feed and sitemap return HTTP 200 and match the generated content after LF normalization | verified |
| Actual article inspection | Release lead used real-browser to inspect the live opening, all 17 vertically listed stages and complete 9,233-character text; final article writing review passes with grade 12.5 | verified |
| Hosted cross-platform integrity | [Integrity run 37743548928](https://github.com/melbinjp/jules-prompts/actions/runs/37743548928) completed successfully at exact `994fda8`; Ubuntu, Windows and the site job passed, including both conformance mutation suites | verified |

8 publication items verified, 0 failed, 0 not verified of 8. The documentation and article
are published; whole-sequence runtime enforcement, the earlier guidance candidate's release
and real-project acceptance remain separate.
