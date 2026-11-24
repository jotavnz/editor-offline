"""Socket guard (security review S-05, engine part).

The engine never needs the network. `install()` replaces the entry points that open or resolve network
connections with functions that raise and record a security event. No exceptions. UNIX-domain sockets are
not available on Windows Python and are not needed. Install it first thing in every entry point (CLI)."""
from __future__ import annotations

import socket
import threading
import time

events: list = []
_lock = threading.Lock()
_orig: dict = {}
_installed = False


class NetworkBlocked(RuntimeError):
    pass


def _record(what: str) -> None:
    with _lock:
        events.append({"t": time.time(), "blocked": what})


def _blocker(what):
    def f(*a, **k):
        _record(what)
        raise NetworkBlocked(f"Conexion de red bloqueada por el motor: {what}")
    return f


def install() -> None:
    global _installed
    if _installed:
        return
    S = socket.socket
    for name in ("connect", "connect_ex", "sendto"):
        _orig[("S", name)] = getattr(S, name)
        setattr(S, name, _blocker(f"socket.{name}"))
    for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "create_connection", "create_server"):
        if hasattr(socket, name):
            _orig[("m", name)] = getattr(socket, name)
            setattr(socket, name, _blocker(f"socket.{name}"))
    _orig[("S", "__init__")] = S.__init__
    real_init = S.__init__

    def init(self, family=-1, type=-1, proto=-1, fileno=None):
        fam = family if family != -1 else socket.AF_INET
        if fileno is None and fam in (socket.AF_INET, socket.AF_INET6):
            _record("socket.socket(AF_INET*)")
            raise NetworkBlocked("Crear sockets de red esta bloqueado por el motor")
        real_init(self, family, type, proto, fileno)

    S.__init__ = init
    _installed = True


def uninstall() -> None:
    """Only for tests."""
    global _installed
    if not _installed:
        return
    for (kind, name), fn in _orig.items():
        if kind == "S":
            setattr(socket.socket, name, fn)
        else:
            setattr(socket, name, fn)
    _orig.clear()
    _installed = False
