"""Length-prefixed JSON framing over TCP.

Wire format: 4-byte big-endian unsigned length N, then N bytes of UTF-8
JSON: {"type": str, "request_id": str|null, "payload": {...}}.
A single recv() is never assumed to be a whole message.
"""

import json
import socket
import struct
from typing import Optional

from config import MAX_MESSAGE_BYTES

_HEADER = struct.Struct("!I")


class ProtocolError(Exception):
    pass


def make_message(msg_type: str, payload: Optional[dict] = None,
                 request_id: Optional[str] = None) -> dict:
    if not isinstance(msg_type, str) or not msg_type:
        raise ProtocolError("message type must be a non-empty string")
    return {"type": msg_type, "request_id": request_id,
            "payload": payload or {}}


def encode_message(message: dict) -> bytes:
    if not isinstance(message, dict) or "type" not in message:
        raise ProtocolError("message must be an object with a 'type'")
    raw = json.dumps(message, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_MESSAGE_BYTES:
        raise ProtocolError("message too large to send")
    return _HEADER.pack(len(raw)) + raw


def _recv_exactly(conn: socket.socket, count: int, allow_clean_eof: bool = False) -> Optional[bytes]:
    data = bytearray()
    while len(data) < count:
        chunk = conn.recv(count - len(data))
        if not chunk:
            if allow_clean_eof and not data:
                return None
            raise ProtocolError("connection closed in the middle of a message")
        data.extend(chunk)
    return bytes(data)


def read_message(conn: socket.socket) -> Optional[dict]:
    """Read one framed message. None means a clean EOF before a new frame."""
    header = _recv_exactly(conn, _HEADER.size, allow_clean_eof=True)
    if header is None:
        return None
    (length,) = _HEADER.unpack(header)
    if length <= 0 or length > MAX_MESSAGE_BYTES:
        raise ProtocolError(f"invalid message length {length}")
    body = _recv_exactly(conn, length)
    try:
        message = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"invalid JSON message: {exc}") from exc
    if not isinstance(message, dict) or not isinstance(message.get("type"), str):
        raise ProtocolError("message must be an object with a string 'type'")
    if not isinstance(message.get("payload", {}), dict):
        raise ProtocolError("message 'payload' must be an object")
    message.setdefault("payload", {})
    message.setdefault("request_id", None)
    return message


def send_message(conn: socket.socket, message: dict) -> None:
    conn.sendall(encode_message(message))
