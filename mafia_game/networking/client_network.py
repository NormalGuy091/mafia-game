"""Client-side TCP transport.

A reader thread owns the socket and pushes every parsed message onto
``inbox`` (a queue.Queue). Callers never touch the socket directly for
reading, so the terminal UI stays responsive while messages stream in.
"""

import queue
import socket
import threading
import uuid
from typing import Callable, Optional

from .protocol import ProtocolError, read_message, send_message


class ClientNetworkError(Exception):
    pass


class ClientNetwork:
    def __init__(self, host: str, port: int, timeout: float = 5.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.inbox: "queue.Queue[dict]" = queue.Queue()
        self._sock: Optional[socket.socket] = None
        self._send_lock = threading.Lock()
        self._reader: Optional[threading.Thread] = None
        self._closed = threading.Event()
        self.connected = False

    def connect(self) -> None:
        if self.connected:
            return
        try:
            sock = socket.create_connection((self.host, self.port),
                                            timeout=self.timeout)
        except OSError as exc:
            raise ClientNetworkError(
                f"could not connect to {self.host}:{self.port} ({exc}). "
                "Is the server running?") from exc
        sock.settimeout(None)
        self._sock = sock
        self._closed.clear()
        self.connected = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True,
                                        name="mafia-client-reader")
        self._reader.start()

    def _read_loop(self) -> None:
        try:
            while not self._closed.is_set() and self._sock is not None:
                message = read_message(self._sock)
                if message is None:
                    break
                self.inbox.put(message)
        except (OSError, ProtocolError):
            pass
        finally:
            was_connected = self.connected
            self.connected = False
            if was_connected and not self._closed.is_set():
                self.inbox.put({"type": "_disconnected", "request_id": None,
                                "payload": {}})

    def send(self, msg_type: str, payload: Optional[dict] = None) -> str:
        if not self.connected or self._sock is None:
            raise ClientNetworkError("not connected to the server")
        request_id = uuid.uuid4().hex
        message = {"type": msg_type, "request_id": request_id,
                   "payload": payload or {}}
        with self._send_lock:
            try:
                send_message(self._sock, message)
            except OSError as exc:
                raise ClientNetworkError(f"failed to send message: {exc}") from exc
        return request_id

    def get_message(self, timeout: Optional[float] = None) -> dict:
        return self.inbox.get(timeout=timeout)

    def close(self) -> None:
        self._closed.set()
        self.connected = False
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    def reconnect(self) -> None:
        """Drop the current socket (if any) and open a fresh connection."""
        self.close()
        # Give the reader thread a moment to finishqueue its sentinel;
        # callers drain the inbox before reconnecting so this is harmless.
        self._closed.clear()
        self.connect()
