"""Authoritative TCP game server.

One thread per connected client plus a timer thread that advances timed
phases. Every state-changing message is validated by the engine, then a
personalised state view is broadcast to each player in the room. Secret
information (roles, session tokens) is only ever sent to its owner
(Mafia teammates additionally learn each other's identities, by design).
"""

import socket
import threading
import time

from game.engine import GameEngine, GameError
from .protocol import ProtocolError, make_message, read_message, send_message

# Message types a client may send before it has joined a room.
_PRE_AUTH = {"ping", "create_room", "join_room", "reconnect"}


class _Session:
    def __init__(self, conn: socket.socket, addr):
        self.conn = conn
        self.addr = addr
        self.room_code = None
        self.player_id = None
        self.send_lock = threading.Lock()
        self.alive = True

    def send(self, msg_type: str, payload=None, request_id=None) -> bool:
        if not self.alive:
            return False
        try:
            with self.send_lock:
                send_message(self.conn, make_message(msg_type, payload, request_id))
            return True
        except (OSError, ProtocolError):
            self.alive = False
            return False


class GameServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 0,
                 engine: GameEngine = None):
        self.engine = engine or GameEngine()
        self.host = host
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind((host, port))
        self._listener.listen(64)
        self._listener.settimeout(0.5)
        self.port = self._listener.getsockname()[1]
        self._sessions = {}            # id(session) -> _Session
        self._sessions_lock = threading.Lock()
        self._stopping = threading.Event()
        self._accept_thread = None
        self._timer_thread = None

    # -- lifecycle ---------------------------------------------------------
    def serve_forever(self) -> None:
        self._timer_thread = threading.Thread(target=self._timer_loop,
                                              daemon=True, name="mafia-timer")
        self._timer_thread.start()
        while not self._stopping.is_set():
            try:
                conn, addr = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            session = _Session(conn, addr)
            with self._sessions_lock:
                self._sessions[id(session)] = session
            threading.Thread(target=self._handle_client, args=(session,),
                             daemon=True, name="mafia-client").start()

    def start_background(self) -> threading.Thread:
        self._accept_thread = threading.Thread(target=self.serve_forever,
                                               daemon=True, name="mafia-server")
        self._accept_thread.start()
        return self._accept_thread

    def stop(self) -> None:
        self._stopping.set()
        try:
            self._listener.close()
        except OSError:
            pass
        with self._sessions_lock:
            sessions = list(self._sessions.values())
        for session in sessions:
            session.alive = False
            try:
                session.conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                session.conn.close()
            except OSError:
                pass

    def _timer_loop(self) -> None:
        while not self._stopping.is_set():
            try:
                for code in self.engine.expire_all():
                    self.broadcast_room(code)
            except Exception:
                # The timer must never die silently from one bad room.
                pass
            self._stopping.wait(0.2)

    # -- session bookkeeping -------------------------------------------------
    def _bind(self, session: _Session, room, player) -> None:
        # A reconnecting player replaces any older live session.
        with self._sessions_lock:
            others = [s for s in self._sessions.values()
                      if s is not session and s.room_code == room.room_code
                      and s.player_id == player.player_id]
        for old in others:
            old.alive = False
            try:
                old.conn.close()
            except OSError:
                pass
        session.room_code = room.room_code
        session.player_id = player.player_id

    def _unbind(self, session: _Session) -> None:
        session.room_code = None
        session.player_id = None

    def _sessions_for_room(self, room_code: str):
        with self._sessions_lock:
            return [s for s in self._sessions.values()
                    if s.alive and s.room_code == room_code and s.player_id]

    def broadcast_room(self, room_code: str) -> None:
        try:
            room = self.engine.get_room(room_code)
        except GameError:
            return
        for session in self._sessions_for_room(room_code):
            if session.player_id not in room.players:
                continue
            session.send("state_update", self.engine.state_for(room, session.player_id))

    def _broadcast_chat(self, room, message: dict) -> None:
        allowed = set(self.engine.chat_recipient_ids(room, message))
        for session in self._sessions_for_room(room.room_code):
            if session.player_id in allowed:
                session.send("chat_message", message)

    # -- per-client handling ---------------------------------------------------
    def _handle_client(self, session: _Session) -> None:
        try:
            while not self._stopping.is_set() and session.alive:
                try:
                    message = read_message(session.conn)
                except (OSError, ProtocolError) as exc:
                    session.send("error", {"code": "PROTOCOL_ERROR",
                                           "message": str(exc)})
                    break
                if message is None:
                    break
                self._dispatch(session, message)
        finally:
            room_code, player_id = session.room_code, session.player_id
            with self._sessions_lock:
                self._sessions.pop(id(session), None)
            session.alive = False
            try:
                session.conn.close()
            except OSError:
                pass
            if room_code and player_id:
                self.engine.disconnect(room_code, player_id)
                self.broadcast_room(room_code)

    def _dispatch(self, session: _Session, message: dict) -> None:
        msg_type = message["type"]
        payload = message.get("payload") or {}
        request_id = message.get("request_id")
        try:
            if msg_type == "ping":
                session.send("pong", {"time": time.time()}, request_id)
                return
            if msg_type not in _PRE_AUTH and not session.player_id:
                raise GameError("UNAUTHORIZED",
                                "join or create a room before sending game actions")

            if msg_type == "create_room":
                room, player = self.engine.create_room(
                    payload.get("name"), payload.get("config"),
                    payload.get("lang") or "en")
                self._after_join(session, room, player, "room_created", request_id)
            elif msg_type == "join_room":
                room, player = self.engine.join_room(
                    payload.get("room_code"), payload.get("name"),
                    payload.get("lang") or "en")
                self._after_join(session, room, player, "room_joined", request_id)
            elif msg_type == "reconnect":
                room, player = self.engine.reconnect(
                    payload.get("room_code"), payload.get("player_id"),
                    payload.get("session_token"), payload.get("lang"))
                self._after_join(session, room, player, "session_restored", request_id)
            elif msg_type == "set_language":
                self.engine.set_language(session.room_code, session.player_id,
                                         payload.get("lang") or "en")
                self.broadcast_room(session.room_code)
            elif msg_type == "start_game":
                self.engine.start_game(session.room_code, session.player_id)
                self.broadcast_room(session.room_code)
            elif msg_type == "set_config":
                self.engine.set_config(session.room_code, session.player_id,
                                       payload.get("config") or {})
                self.broadcast_room(session.room_code)
            elif msg_type in ("vote", "night_vote", "day_vote"):
                target = (payload.get("target_id") or payload.get("target_player_id")
                          or payload.get("target"))
                if not target:
                    raise GameError("INVALID_VOTE", "missing target_player_id")
                self.engine.cast_vote(session.room_code, session.player_id, target)
                self.broadcast_room(session.room_code)
            elif msg_type == "chat":
                room, chat_msg = self.engine.chat(
                    session.room_code, session.player_id, payload.get("text", ""))
                self._broadcast_chat(room, chat_msg)
            elif msg_type == "restart_game":
                self.engine.restart_game(session.room_code, session.player_id)
                self.broadcast_room(session.room_code)
            elif msg_type == "leave_room":
                code = session.room_code
                room = self.engine.leave_room(code, session.player_id)
                self._unbind(session)
                session.send("left_room", {"room_code": code}, request_id)
                if room is not None:
                    self.broadcast_room(code)
            else:
                raise GameError("UNKNOWN_TYPE", f"unknown message type: {msg_type}")
        except GameError as exc:
            session.send("error", {"code": exc.code, "message": exc.message},
                         request_id)

    def _after_join(self, session, room, player, response_type, request_id) -> None:
        self._bind(session, room, player)
        session.send(response_type, {
            "room_code": room.room_code,
            "player_id": player.player_id,
            "session_token": player.session_token,
            "player_name": player.name,
        }, request_id)
        self.broadcast_room(room.room_code)


def run_server(host: str, port: int) -> int:
    server = GameServer(host=host, port=port)
    print(f"Mafia server listening on {host}:{server.port} "
          f"(Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        server.stop()
    return 0
