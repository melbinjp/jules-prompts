---
layout: guide
excerpt_separator: ""
title: "Workstation install template"
description: "What the bootstrap installs, where, and how each piece is checked. The same Python installer core (python -m lair.installer) runs on every host; the per-platform scripts only create a hash-locked venv and call it."
permalink: /conductor/templates/workstation-install.html
kind: template
file: "templates/workstation-install.md"
source_url: /.well-known/agent-skills/conductor/templates/workstation-install.md
toc: [{"id": "one-config-file", "title": "One config file"}, {"id": "projects", "title": "Projects"}, {"id": "clients-and-tokens", "title": "Clients and tokens"}, {"id": "harness-facts-this-relies-on-checked-against-vendor-docs-on-2026-10-16", "title": "Harness facts this relies on (checked against vendor docs on 2026-10-16)"}, {"id": "the-roster", "title": "The roster"}, {"id": "check", "title": "Check"}]
---
{% raw %}What the bootstrap installs, where, and how each piece is checked (`../guidance/workstation.md §Installing it`).
The same Python installer core (`python -m lair.installer`) runs on every host; the per-platform
scripts only create a hash-locked venv and call it.

| Host | Command | Service supervised by |
|---|---|---|
| Linux (desktop, server, cloud VM) | `sudo ./bootstrap/install.sh service ...` | systemd unit, account `lair` |
| macOS | `sudo ./bootstrap/install.sh service ...` | launchd daemon, account `_lair` |
| Windows | `.\bootstrap\install.ps1 service ...` (elevated) | boot-time scheduled task, account `lair-svc` |
| Any container host | `docker compose -f deploy/docker-compose.yml up -d` | the container runtime, user 10001 |
| Agents, verifiers, the owner | `install.sh client` or `install.ps1 client` | not a service: a client config and the harness files |

Add `--dry-run` to see every step first. Administrator commands run only with `--apply`.

## One config file {#one-config-file}

The service reads one JSON file (`lair serve --config <file>`; default from the platform layer):
the state folder, the listen address (`https://` for remote agents, a local socket otherwise), TLS
and optional client CA, the roster source (the quality-gates repository at a pinned ref) with the
pinned owner key(s), the anchor sinks, and the workspace roots (folders, git URLs, or `service:` for
projects the service holds itself). A client reads its own file: server URL, CA, token file and
default project. Nothing depends on a drive letter, a registry key or one machine.

## Projects {#projects}

`lair queue register <name> <location>`: a local folder, a git URL (`git+https://...`), or `-` for a
project held by the service, such as a physical installation or a client workshop, with no folder
or repository at all. Evidence is uploaded to the service and stored by its SHA-256.

## Clients and tokens {#clients-and-tokens}

On the service host: `lair token issue --name agent-1 --role agent` (roles agent, verifier, owner,
ops). Give each client only its own token. Cloud agents (for example Jules) set `LAIR_SERVER`,
`LAIR_TOKEN` and `LAIR_PROJECT` in their environment settings and run the same commands.

## Harness facts this relies on (checked against vendor docs on 2026-10-16) {#harness-facts-this-relies-on-checked-against-vendor-docs-on-2026-10-16}

- **Claude Code**: managed settings cannot be overridden by user or project settings; on Windows the
  file is C:\Program Files\ClaudeCode\managed-settings.json; for other systems use the location in
  Claude Code's managed-settings docs (the installer prints it, and does not guess). PreToolUse can
  deny; Stop can block; SessionStart can add context. Cloud sessions read only server-managed
  settings, so cloud agents rely on the service and CI, not on local hooks.
- **Codex**: hooks.json with PreToolUse and Stop; not verified on Windows, so treat it as unhooked there.
- **Cursor**: hooks.json `version: 1`, `beforeShellExecution`, `preToolUse`, `stop`, `failClosed`.

## The roster {#the-roster}

The owner keeps `roster/roster.json` in the quality-gates repository and signs it with
`lair roster sign`. It lists the service public key (`lair service-key`), each verifier's kind,
operator, roles and public key, each doer agent with its operator, each instrument's calibration
date, certificate and uncertainty, and the policy floor per class. Verifiers create keys with
`lair keygen` on their own devices.

## Check {#check}

`lair token list`, `lair service-key`, `GET /v1/health`; in each harness, ask the agent to run
`git commit --no-verify` in a managed repository and confirm the denial. A harness that does not deny
is recorded as unhooked.
{% endraw %}
