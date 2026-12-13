"""Protocol framing, multiple connections, isolation, reconnect, privacy."""

import queue
import socket
import threading
import time

import pytest

from game.engine import GameEngine
from networking.client_network import ClientNetwork
from networking.protocol import ProtocolError, encode_message, read_message
from networking.server_network import GameServer

# Long enough that sequential client waits cannot race a phase expiry;
# votes still resolve Night/Voting instantly when everyone has voted.
FAST_CONFIG = {"night_seconds": 10, "day_seconds": 3, "voting_seconds": 10,
               "role_reveal_seconds": 3}


# -- framing -------------------------------------------------------------------

def test_fragmented_message_is_reassembled():
    a, b = socket.socketpair()
    msg = {"type": "chat", "request_id": "1", "payload": {"text": "hello"}}
    wire = encode_message(msg)
    for i in range(len(wire)):  # one byte at a time
        a.sendall(wire[i:i + 1])
    assert read_message(b) == msg
    a.close(); b.close()


def test_coalesced_messages_are_split():
    a, b = socket.socketpair()
    m1 = {"type": "ping", "request_id": None, "payload": {}}
    m2 = {"type": "chat", "request_id": None, "payload": {"text": "hi"}}
    a.sendall(encode_message(m1) + encode_message(m2))
    assert read_message(b) == m1
    assert read_message(b) == m2
    a.close(); b.close()


def test_clean_eof_returns_none():
    a, b = socket.socketpair()
    a.close()
    assert read_message(b) is None
    b.close()


def test_oversized_length_rejected():
    a, b = socket.socketpair()
    a.sendall((10 ** 9).to_bytes(4, "big") + b"x")
    with pytest.raises(ProtocolError):
        read_message(b)
    a.close(); b.close()


# -- live server -----------------------------------------------------------------

class RawClient:
    """Thin ClientNetwork wrapper remembering the latest state per room."""

    def __init__(self, port):
        self.net = ClientNetwork("127.0.0.1", port)
        self.net.connect()
        self.buffer = []
        self.latest_state = None
        self.session = None
        self.errors = []
        self.chats = []

    def send(self, msg_type, payload=None):
        return self.net.send(msg_type, payload or {})

    def pump_until(self, predicate, timeout=8.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            while self.buffer:
                msg = self.buffer.pop(0)
                if self._note(msg) and predicate(msg):
                    return msg
            try:
                msg = self.net.get_message(timeout=max(0.05, deadline - time.monotonic()))
            except queue.Empty:
                break
            if msg["type"] == "_disconnected":
                raise AssertionError("client unexpectedly disconnected")
            if self._note(msg) and predicate(msg):
                return msg
            if not predicate(msg):
                # Keep non-matching messages for later predicates, except
                # state updates which are superseded by newer ones.
                if msg["type"] != "state_update":
                    self.buffer.append(msg)
        raise AssertionError(f"timed out waiting for message; errors={self.errors}")

    def _note(self, msg):
        if msg["type"] == "state_update":
            self.latest_state = msg["payload"]
        elif msg["type"] == "error":
            self.errors.append(msg["payload"])
        elif msg["type"] == "chat_message":
            self.chats.append(msg["payload"])
        return True

    def wait_state(self, predicate=lambda s: True, timeout=8.0):
        if self.latest_state is not None and predicate(self.latest_state):
            return self.latest_state
        self.pump_until(lambda m: m["type"] == "state_update"
                        and predicate(m["payload"]), timeout)
        return self.latest_state

    def close(self):
        self.net.close()


def make_client(server):
    client = RawClient(server.port)
    return client


def create_and_join(server, names, config=FAST_CONFIG):
    """Create a room with `names`; returns (host_client, [clients], code)."""
    host = make_client(server)
    host.send("create_room", {"name": names[0], "config": config})
    resp = host.pump_until(lambda m: m["type"] == "room_created")
    host.session = resp["payload"]
    code = resp["payload"]["room_code"]
    clients = []
    for name in names[1:]:
        client = make_client(server)
        client.send("join_room", {"room_code": code, "name": name})
        resp = client.pump_until(lambda m: m["type"] == "room_joined")
        client.session = resp["payload"]
        clients.append(client)
    host.wait_state(lambda s: s["public"]["player_count"] == len(names))
    return host, clients, code


def test_multiple_simultaneous_connections_and_rooms(server):
    host_a, others_a, code_a = create_and_join(server, ["A1", "A2", "A3", "A4"])
    host_b, others_b, code_b = create_and_join(server, ["B1", "B2", "B3", "B4"])
    assert code_a != code_b
    state_a = host_a.wait_state()
    state_b = host_b.wait_state()
    assert state_a["public"]["room_code"] == code_a
    assert state_b["public"]["room_code"] == code_b
    names_a = {p["name"] for p in state_a["public"]["players"]}
    names_b = {p["name"] for p in state_b["public"]["players"]}
    assert names_a == {"A1", "A2", "A3", "A4"}
    assert names_b == {"B1", "B2", "B3", "B4"}


def test_session_isolation_and_unauthorized_access(server):
    host, others, code = create_and_join(server, ["H", "P2", "P3", "P4"])
    stranger = make_client(server)
    stranger.send("start_game", {})
    err = stranger.pump_until(lambda m: m["type"] == "error")
    assert err["payload"]["code"] == "UNAUTHORIZED"
    # A player bound to room A cannot act on room B through the engine:
    # its session has no room B binding at all.
    stranger.send("join_room", {"room_code": code, "name": "H"})
    err = stranger.pump_until(lambda m: m["type"] == "error")
    assert "already taken" in err["payload"]["message"]
    for c in [host, stranger, *others]:
        c.close()


def test_private_roles_over_the_wire(server):
    host, others, code = create_and_join(server, ["H", "P2", "P3", "P4", "P5"])
    host.send("start_game", {})
    clients = [host, *others]
    for c in clients:
        state = c.wait_state(lambda s: s["public"]["phase"] == "role_reveal")
        assert state["private"]["your_role"] in ("mafia", "civilian")
        if state["private"]["your_role"] == "civilian":
            assert all(p["role"] is None for p in state["public"]["players"])
    mafias = [c for c in clients
              if c.latest_state["private"]["your_role"] == "mafia"]
    assert len(mafias) == 1
    for c in clients:
        c.close()


def test_disconnect_and_reconnect_over_the_wire(server):
    host, others, code = create_and_join(server, ["H", "P2", "P3", "P4"])
    victim = others[0]
    creds = dict(victim.session)
    victim.close()
    time.sleep(0.5)
    host.wait_state(lambda s: any(
        p["player_id"] == creds["player_id"] and not p["connected"]
        for p in s["public"]["players"]))
    rejoined = make_client(server)
    rejoined.send("reconnect", creds)
    resp = rejoined.pump_until(lambda m: m["type"] == "session_restored")
    assert resp["payload"]["player_id"] == creds["player_id"]
    state = rejoined.wait_state()
    me = next(p for p in state["public"]["players"]
              if p["player_id"] == creds["player_id"])
    assert me["connected"] is True
    rejoined.close(); host.close()
    for c in others[1:]:
        c.close()


def test_invalid_token_reconnect_rejected(server):
    host, others, code = create_and_join(server, ["H", "P2", "P3", "P4"])
    bad = make_client(server)
    bad.send("reconnect", {"room_code": code,
                           "player_id": others[0].session["player_id"],
                           "session_token": "nope"})
    err = bad.pump_until(lambda m: m["type"] == "error")
    assert err["payload"]["code"] == "UNAUTHORIZED"
    for c in [host, bad, *others]:
        c.close()
