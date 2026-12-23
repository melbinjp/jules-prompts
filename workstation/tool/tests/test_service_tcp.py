"""The Windows default transport: loopback TCP (tcp:127.0.0.1:<port>), JSON frames only."""
import socket
import threading

import pytest

from lair import service
from lair.core import GateError


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_tcp_loopback_round_trip(home, people):
    addr = f"tcp:127.0.0.1:{free_port()}"
    ready, stop = threading.Event(), threading.Event()
    threading.Thread(target=service.serve, args=(addr, home, people.path, ready, stop), daemon=True).start()
    assert ready.wait(5)
    key = service.call(addr, "service_key")
    assert key
    with pytest.raises(GateError):
        service.call(addr, "no-such-op")
    stop.set()


def test_tcp_refuses_non_loopback():
    with pytest.raises(GateError, match="loopback"):
        service._addr("tcp:0.0.0.0:47321")
