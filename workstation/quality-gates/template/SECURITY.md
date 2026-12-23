# Security policy

## Reporting a vulnerability
Use GitHub's private vulnerability reporting on this repository (Security → Report a
vulnerability). Do not open a public issue. Expect an acknowledgement within 3 working days.

## Supported versions
Only the latest release on `main` receives fixes.

## How this project is checked
Every pull request runs secret scanning (gitleaks, full history), code scanning (CodeQL or
semgrep) and a dependency audit, through the `gates` workflow. Dependabot raises dependency
updates weekly. Secrets live outside the repository; `.env.example` lists names only.
