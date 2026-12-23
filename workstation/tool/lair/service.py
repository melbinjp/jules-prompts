"""lair serve: the service that owns state. Agents talk to it; they never write the store.

Transports, chosen by the listen address in the service config:
  https://host:port   remote clients anywhere (cloud agents, other machines, CI). TLS is required off
                      loopback; with tls.client_ca every client also needs a certificate (mTLS). Every
                      request carries a bearer token (tokens.py) that names the caller and its role.
  http://127.0.0.1:p  the same API without TLS, loopback only (a reverse proxy may terminate TLS).
  unix:/path, tcp:127.0.0.1:p, \\\\.\\pipe\\name   local clients via multiprocessing.connection.
Messages are JSON via send_bytes/recv_bytes; nothing is unpickled, so a client cannot run code in the
service. Authorization is per operation and needs no OS peer identity: doer steps need a lease token,
approvals need roster signatures, queue changes need the owner's signature.

Production: run as a dedicated account (platform.py) or in a container, alone owning the home folder. Verify
commands run as that account too unless a runner account is configured; see the threat model.
"""
from __future__ import annotations

import json
import sys
import threading
from multiprocessing.connection import Client, Listener
from pathlib import Path

from . import evidence as ev
from .core_util import GateError

MAX = 64 * 1024 * 1024


def _local(address: str) -> str:
    return address[5:] if address.startswith("unix:") else address


def _family(address: str) -> str:
    if address.startswith("tcp:"):
        return "AF_INET"
    return "AF_PIPE" if address.startswith("\\\\.\\pipe\\") else "AF_UNIX"


def _addr(address: str):
    """tcp:127.0.0.1:47321 -> a loopback socket; anything else is a pipe name or socket path."""
    if address.startswith("tcp:"):
        host, port = address[4:].rsplit(":", 1)
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise GateError("the lair service listens on loopback only")
        return (host, int(port))
    return address


def handle(raw: bytes, home: Path, roster: Path, cfg: dict | None = None, token: str | None = None,
           remote: bool = False) -> bytes:
    from .api import execute
    try:
        req = json.loads(raw)
        if not isinstance(req, dict) or not isinstance(req.get("args", {}), dict):
            raise ValueError("bad request")
        op, args = str(req["op"]), req.get("args", {})
        if remote:
            from . import tokens
            from .store import Store
            tokens.authorize(tokens.authenticate(Store(home), token), op, args)
            args.pop("root", None)  # a remote caller's paths mean nothing here; it names the project
        res = {"ok": True, "result": execute(op, args, home, roster, cfg)}
    except (GateError, ev.EvidenceError, ValueError, KeyError, TypeError) as e:
        res = {"ok": False, "error": str(e) or type(e).__name__}
    return json.dumps(res).encode()


def serve(address: str, home: Path, roster: Path, ready: threading.Event | None = None,
          stop: threading.Event | None = None, cfg: dict | None = None) -> None:
    if address.startswith(("http://", "https://")):
        return serve_http(address, home, roster, cfg or {}, ready, stop)
    address = _local(address)
    if _family(address) == "AF_UNIX":
        Path(address).parent.mkdir(parents=True, exist_ok=True)
        Path(address).unlink(missing_ok=True)
    with Listener(_addr(address), family=_family(address)) as ln:
        if ready:
            ready.set()
        while not (stop and stop.is_set()):
            try:
                conn = ln.accept()
            except OSError:
                break

            def one(c=conn):
                with c:
                    try:
                        c.send_bytes(handle(c.recv_bytes(MAX), home, roster, cfg))
                    except (EOFError, OSError):
                        pass
            threading.Thread(target=one, daemon=True).start()


LOOPBACK = ("127.0.0.1", "localhost", "::1")


def _http_ctx(cfg: dict):
    import ssl
    tls = cfg.get("tls", {})
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(tls["cert"], tls["key"])
    if tls.get("client_ca"):
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(tls["client_ca"])
    return ctx


def serve_http(address: str, home: Path, roster: Path, cfg: dict, ready=None, stop=None) -> None:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlsplit
    u = urlsplit(address)
    host, port = u.hostname, u.port or (443 if u.scheme == "https" else 80)
    if u.scheme == "http" and host not in LOOPBACK:
        raise GateError("plain http is loopback only; use https (tls.cert, tls.key) to listen on a network")

    class H(BaseHTTPRequestHandler):
        server_version = "lair"

        def _send(self, code: int, body: bytes) -> None:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/v1/health":
                return self._send(200, b'{"ok":true}')
            self._send(404, b'{"ok":false,"error":"not found"}')

        def do_POST(self):
            if self.path != "/v1/op":
                return self._send(404, b'{"ok":false,"error":"not found"}')
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX:
                return self._send(413, b'{"ok":false,"error":"too large"}')
            auth = self.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else None
            out = handle(self.rfile.read(n), home, roster, cfg, token, remote=True)
            self._send(200 if json.loads(out)["ok"] else 403 if b"token" in out or b"may not" in out
                       or b"authentication" in out else 400, out)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer((host, port), H)
    if u.scheme == "https":
        srv.socket = _http_ctx(cfg).wrap_socket(srv.socket, server_side=True)
    if ready:
        ready.set()
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        while not (stop and stop.wait(0.2)):
            pass
    finally:
        srv.shutdown()
        srv.server_close()


def call_http(url: str, op: str, args: dict, cc: dict) -> dict:
    import ssl
    import urllib.error
    import urllib.request
    ctx = None
    if url.startswith("https://"):
        ctx = ssl.create_default_context(cafile=cc.get("ca"))
        if cc.get("client_cert"):
            ctx.load_cert_chain(cc["client_cert"], cc.get("client_key"))
    req = urllib.request.Request(url.rstrip("/") + "/v1/op", data=json.dumps({"op": op, "args": args}).encode(),
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {cc['token']}"} if cc.get("token") else {})})
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=600) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        res = json.loads(e.read() or b'{"ok":false,"error":"http error"}')
    except (urllib.error.URLError, OSError) as e:
        raise GateError(f"the lair service is not reachable at {url} ({e})")
    if not res["ok"]:
        raise GateError(res["error"])
    return res["result"]


def call(address: str, op: str, **args) -> dict:
    if address.startswith(("http://", "https://")):
        from . import config
        return call_http(address, op, args, config.client())
    address = _local(address)
    try:
        with Client(_addr(address), family=_family(address)) as c:
            c.send_bytes(json.dumps({"op": op, "args": args}).encode())
            res = json.loads(c.recv_bytes(MAX))
    except (FileNotFoundError, ConnectionError, OSError) as e:
        raise GateError(f"the lair service is not reachable at {address} ({type(e).__name__}); "
                        "it runs as its own account (lair serve); ask the owner")
    if not res["ok"]:
        raise GateError(res["error"])
    return res["result"]


if __name__ == "__main__":
    serve(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
