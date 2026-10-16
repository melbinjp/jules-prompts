# Platform- and host-independent lair, non-repo projects

- **Platform layer** (`lair/platform.py`): one interface for Linux (systemd), macOS (launchd), Windows (a boot-time scheduled task as lair-svc) and container (no unit). Each platform gives the system config path, state, client config, service account and unit text. No other module has a Windows path.
- **One config file** (`lair/config.py`) holds:
  - home and the listen address (https, loopback http, unix or tcp)
  - TLS and the client CA
  - the roster source, ref and owner keys
  - the anchor sinks and the workspaces

  The client config holds the server, CA, token file and project. The registry and the hardcoded workspace are gone.
- **Remote service** (`service.py`, `tokens.py`):
  - HTTPS with an optional mTLS and a per-client bearer token (hashed, expiring, revocable) carrying a role: agent, verifier, owner or ops.
  - Plain HTTP is allowed on loopback only.
  - Remote callers name a project and cannot send paths.
  - A token is bound to its own identity for claims and signatures.
- **Signed roster in quality-gates** (`roster.py`):
  - `lair roster sign`, `verify` and `sync`.
  - The service loads the roster from a path or a git URL at a pinned ref and refuses it unless a pinned owner key signed it.
  - CI checks the same signature (`verify-pack --owner-key`).
- **Non-repo projects**: `lair queue register <name> -` creates a project held by the service. Git URLs (`git+...`) are cloned by the service.
  - The client uploads the spec and evidence; files are stored by SHA-256.
  - The chain is returned to the client.
  - The report shows each project's location kind.
- **Anchoring without git**: the sinks are `file:` (an append-only JSONL file, fsynced, meant for replicated or write-once storage), `git+` and `-`. The default is a file sink.
- **Installers**:
  - one Python installer core (`lair/installer.py`, with dry-run, prefix and apply options)
  - `bootstrap/install.sh` (Linux, macOS) and `bootstrap/install.ps1` (Windows)
  - a container image and compose file, and a devcontainer
  - the harness files are now templates rendered with the host's Python path
- **Tests**: test_platform, test_installer, test_remote (tokens, roles, TLS, mTLS, loopback, signed roster from a file and from git) and test_nogit_e2e (hardware and ops projects with no git on PATH). These pass on the box and inside the container.
