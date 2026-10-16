# Quality: what this project must meet

- **Tier:** full | standard | basic (decided by: <owner>, <date>; from quality-gates/repos.json)
- **Verify command:** `<one command that runs lint, typecheck, tests and build locally>`
- **Coverage floor:** <n>% lines. Raised when real coverage exceeds it by 5 points; never lowered
  without an owner decision recorded here.

## Acceptance for a release
- <the observable behaviours a user relies on, each with how it is checked>

## Release lanes
- **Normal:** PR → gate green → independent review → merge → deploy from `main`.
- **Hotfix:** same gate; review may follow merge within 24 hours, recorded here.

## Exceptions in force
| Rule | Scope | Authorised by | Expires |
|---|---|---|---|
