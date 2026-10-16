#!/bin/sh
# Linux and macOS: one command. Creates a venv from the hash lock, then hands over to the shared
# Python installer core (python -m lair.installer). Example:
#   sudo ./bootstrap/install.sh service --listen https://0.0.0.0:8443 --tls-cert ... --tls-key ... \
#        --roster-source git+https://github.com/<owner>/quality-gates.git --roster-ref <sha> --owner-key <pub>
#   ./bootstrap/install.sh client --server https://lair.example:8443 --ca ca.pem --token-file ~/.lair-token
set -eu
KIT=$(cd "$(dirname "$0")/.." && pwd)
PREFIX=${LAIR_PREFIX:-/opt/lair}
[ "$(id -u)" = 0 ] || PREFIX=${LAIR_PREFIX:-$HOME/.local/share/lair}
PY=${PYTHON:-python3}
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "python 3.11+ required" >&2; exit 1; }
"$PY" -m venv "$PREFIX/venv"
LOCK="$KIT/tool/requirements.linux.lock"
[ "$(uname -s)" = Darwin ] && LOCK="$KIT/tool/requirements.macos.lock"
if [ -f "$LOCK" ]; then
  "$PREFIX/venv/bin/pip" install -q --require-hashes --no-deps -r "$LOCK"
else
  echo "no hash lock for this platform ($LOCK); refusing an unpinned install" >&2; exit 1
fi
mkdir -p "$PREFIX/lib" && rm -rf "$PREFIX/lib/lair" && cp -R "$KIT/tool/lair" "$PREFIX/lib/lair"
SITE=$("$PREFIX/venv/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
echo "$PREFIX/lib" > "$SITE/lair.pth"
cd "$KIT/tool" && exec "$PREFIX/venv/bin/python" -m lair.installer "$@" --python "$PREFIX/venv/bin/python"
