"""Interactive terminal client.

One process = one player with its own socket/session. A reader thread
(ClientNetwork) feeds parsed messages into a queue; a stdin thread feeds
typed commands into another queue; the main loop renders messages and
executes commands, so the terminal never blocks on the network.
"""

import queue
import re
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from config import TIE_RULES
from networking.client_network import ClientNetwork, ClientNetworkError
from .display import render_chat, render_state, resolve_target

PROMPT = "mafia> "
RESPONSE_TYPES = {"room_created", "room_joined", "session_restored",
                  "error", "left_room"}


class ClientApp:
    def __init__(self, host: str, port: int, name: Optional[str] = None,
                 room_code: Optional[str] = None, auto_create: bool = False,
                 room_code_file: Optional[str] = None, stdin=None, stdout=None,
                 lang: str = "en"):
        self.network = ClientNetwork(host, port)
        self.name = name
        self.lang = lang if lang in ("en", "id") else "en"
        self.room_code = room_code
        self.auto_create = auto_create
        self.room_code_file = room_code_file
        self._stdin = stdin if stdin is not None else sys.stdin
        self._out = stdout if stdout is not None else sys.stdout
        self._pending = []                 # messages buffered while waiting
        self._input_queue: "queue.Queue[str]" = queue.Queue()
        self._credentials = None           # {room_code, player_id, session_token}
        self.in_room = False
        self.last_state = None
        self._quit = False
        self._reconnect_at = None
        self._warned_seconds = set()

    # -- output --------------------------------------------------------------
    def print(self, text: str = "") -> None:
        print(text, file=self._out, flush=True)

    def _prompt(self) -> None:
        print(PROMPT, end="", file=self._out, flush=True)

    # -- message plumbing ------------------------------------------------------
    def _next_message(self, timeout: float) -> Optional[dict]:
        if self._pending:
            return self._pending.pop(0)
        try:
            return self.network.get_message(timeout=timeout)
        except queue.Empty:
            return None

    def _wait_for(self, types, timeout: float = 10.0) -> Optional[dict]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._next_message(timeout=max(0.05, deadline - time.monotonic()))
            if msg is None:
                continue
            if msg["type"] == "_disconnected":
                raise ClientNetworkError("connection to the server was lost")
            if msg["type"] in types:
                return msg
            self._pending.append(msg)
        return None

    def _drain_pending(self) -> None:
        while self._pending:
            self._handle_message(self._pending.pop(0))
        while True:
            try:
                msg = self.network.get_message(timeout=0)
            except queue.Empty:
                break
            self._handle_message(msg)

    # -- session helpers ---------------------------------------------------------
    def _store_credentials(self, payload: dict) -> None:
        self._credentials = {
            "room_code": payload.get("room_code"),
            "player_id": payload.get("player_id"),
            "session_token": payload.get("session_token"),
        }
        self.in_room = True
        self.room_code = payload.get("room_code")
        if self.room_code_file:
            Path(self.room_code_file).write_text(str(self.room_code), encoding="utf-8")

    def _send(self, msg_type: str, payload=None) -> None:
        try:
            self.network.send(msg_type, payload or {})
        except ClientNetworkError as exc:
            self.print(f"Error: {exc}")

    def _create_room(self) -> bool:
        if not self.name:
            self.print("Set your name first:  name <your name>")
            return False
        self._send("create_room", {"name": self.name, "lang": self.lang})
        return True

    def _join_room(self, code: str) -> bool:
        if not self.name:
            self.print("Set your name first:  name <your name>")
            return False
        self._send("join_room", {"room_code": code.upper(), "name": self.name,
                                 "lang": self.lang})
        return True

    def _wait_for_room_code_file(self, timeout: float = 60.0) -> Optional[str]:
        path = Path(self.room_code_file)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            # Stay responsive to shutdown while waiting for the host client.
            if path.exists():
                text = path.read_text(encoding="utf-8", errors="ignore").strip()
                if re.fullmatch(r"[A-Z0-9]{4,8}", text):
                    return text
            time.sleep(0.25)
        return None

    # -- rendering -----------------------------------------------------------------
    def _handle_message(self, msg: dict) -> None:
        msg_type = msg["type"]
        payload = msg.get("payload") or {}
        if msg_type == "_disconnected":
            if self.in_room and not self._quit:
                self.print("\nConnection lost. Reconnecting...")
                self._reconnect_at = time.monotonic() + 2.0
            return
        if msg_type in ("room_created", "room_joined", "session_restored"):
            self._store_credentials(payload)
            self.print(f"Joined room {payload.get('room_code')} as "
                       f"{payload.get('player_name')}.")
            return
        if msg_type == "left_room":
            self.in_room = False
            self._credentials = None
            self.last_state = None
            self.print("You left the room.")
            return
        if msg_type == "state_update":
            self.last_state = payload
            # Warn once per phase countdown at 5,4,3,2,1 seconds.
            phase = payload["public"]["phase"]
            remaining = payload["public"].get("seconds_remaining")
            if remaining is not None and remaining <= 5 and phase not in ("lobby", "game_over"):
                key = (phase, remaining, payload["public"]["room_code"])
                if key not in self._warned_seconds:
                    self._warned_seconds.add(key)
            for line in render_state(payload):
                self.print(line)
            self._prompt()
            return
        if msg_type == "chat_message":
            for line in render_chat(payload):
                self.print(line)
            self._prompt()
            return
        if msg_type == "error":
            self.print(f"Error [{payload.get('code', 'ERROR')}]: "
                       f"{payload.get('message', 'unknown error')}")
            self._prompt()
            return
        if msg_type == "pong":
            return

    # -- commands ---------------------------------------------------------------------
    def _show_help(self) -> None:
        in_room = self.in_room
        lines = [
            "Commands:",
            "  help                 show this help",
            "  quit / exit          leave and close this client",
        ]
        if not in_room:
            lines += [
                "  name <name>        set your player name",
                "  create             create a new room (you become host)",
                "  join <CODE>        join a room by its 6-letter code",
            ]
        else:
            lines += [
                "  start              (host) start the game",
                "  vote <#>           vote a player out (by seat #, name, or id)",
                "  say <text>         send chat (in Day just type the text)",
                "  tie <rule>         (host+lobby) no_elimination | runoff | random_elimination",
                "  mafia <n|auto>     (host+lobby) set the Mafia count",
                "  lang <en|id>       language for role texts from the server",
                "  night-time <sec>   (host+lobby) night length in seconds",
                "  day-time <sec>     (host+lobby) day discussion length",
                "  vote-time <sec>    (host+lobby) voting length",
                "  restart            (host, after game over) restart to lobby",
                "  leave              leave the room (stays connected to the server)",
                "  players            re-show the current player list",
            ]
        lines.append("  Examples:  name Alex   |   join XK4P9Q   |   vote 3   |   say hi all")
        for line in lines:
            self.print(line)

    def _handle_command(self, raw: str) -> None:
        text = raw.strip()
        if not text:
            return
        if text in ("quit", "exit"):
            self._quit = True
            return

        # Plain text is chat while in a room.
        if not text.startswith("/") and " " not in text and self.in_room \
                and text not in ("help", "start", "restart", "leave", "players"):
            self._send("chat", {"text": text})
            return

        parts = text.lstrip("/").split(None, 1)
        command = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if command == "help":
            self._show_help()
        elif command == "name":
            if not arg:
                self.print("Usage: name <your name>")
            elif self.in_room:
                self.print("You are already in a room; names cannot change mid-game.")
            else:
                self.name = arg
                self.print(f"Name set to {arg}")
        elif command == "create":
            if self.in_room:
                self.print("You are already in a room. Use 'leave' first.")
            else:
                self._create_room()
        elif command == "join":
            if self.in_room:
                self.print("You are already in a room. Use 'leave' first.")
            elif not arg:
                self.print("Usage: join <ROOM_CODE>")
            else:
                self._join_room(arg)
        elif not self.in_room:
            self.print("You are not in a room yet. Type 'help' for commands.")
        elif command == "start":
            self._send("start_game", {})
        elif command == "restart":
            self._send("restart_game", {})
        elif command == "leave":
            self._send("leave_room", {})
        elif command == "players":
            if self.last_state:
                for line in render_state(self.last_state):
                    self.print(line)
            else:
                self.print("No state received yet.")
        elif command == "lang":
            if arg not in ("en", "id"):
                self.print("Usage: lang <en|id>")
            else:
                self.lang = arg
                self._send("set_language", {"lang": arg})
        elif command == "vote":
            if not arg:
                self.print("Usage: vote <seat number, name, or player id>")
                return
            target_id = resolve_target(arg, self.last_state)
            if target_id is None:
                self.print(f"Unknown target {arg!r}. Use a seat number from the list.")
                return
            self._send("vote", {"target_id": target_id})
        elif command in ("say", "chat"):
            if not arg:
                self.print("Usage: say <text>")
            else:
                self._send("chat", {"text": arg})
        elif command == "tie":
            if arg not in TIE_RULES:
                self.print(f"Usage: tie <{' | '.join(TIE_RULES)}>")
            else:
                self._send("set_config", {"config": {"tie_rule": arg}})
        elif command == "mafia":
            value = None if arg == "auto" else arg
            if value is not None and not arg.isdigit():
                self.print("Usage: mafia <positive number|auto>")
            else:
                self._send("set_config",
                           {"config": {"mafia_count": None if value is None else int(value)}})
        elif command in ("night-time", "day-time", "vote-time"):
            key = {"night-time": "night_seconds", "day-time": "day_seconds",
                   "vote-time": "voting_seconds"}[command]
            if not arg.isdigit():
                self.print(f"Usage: {command} <seconds>")
            else:
                self._send("set_config", {"config": {key: int(arg)}})
        elif text and not text.startswith("/"):
            self._send("chat", {"text": text})
        else:
            self.print(f"Unknown command {command!r}. Type 'help'.")

    # -- input thread -------------------------------------------------------------------
    def _input_loop(self) -> None:
        try:
            for line in self._stdin:
                self._input_queue.put(line.rstrip("\n"))
        except Exception:
            pass
        self._input_queue.put("quit")

    # -- reconnection ---------------------------------------------------------------------
    def _try_reconnect(self) -> bool:
        if not self._credentials:
            return False
        try:
            self.network.reconnect()
            payload = dict(self._credentials)
            payload["lang"] = self.lang
            self._send("reconnect", payload)
            msg = self._wait_for({"session_restored", "error"}, timeout=5.0)
            if msg is not None and msg["type"] == "session_restored":
                self.print("Reconnected to the game.")
                self._reconnect_at = None
                return True
            if msg is not None:
                self.print(f"Reconnect rejected: {msg['payload'].get('message')}")
                self._reconnect_at = None
                self.in_room = False
                return False
        except ClientNetworkError as exc:
            self.print(f"Reconnect failed ({exc}); retrying...")
        self._reconnect_at = time.monotonic() + 3.0
        return False

    # -- main -------------------------------------------------------------------------------
    def run(self) -> int:
        try:
            self.network.connect()
        except ClientNetworkError as exc:
            self.print(f"Error: {exc}")
            return 1
        self.print("Connected to the Mafia server.")
        try:
            return self._run_connected()
        except KeyboardInterrupt:
            self.print("\nGoodbye.")
            return 0
        finally:
            self.network.close()

    def _run_connected(self) -> int:
        # Resolve the player name, then room entry, before the command loop.
        if not self.in_room:
            if not self.name and not self.auto_create:
                # Interactive prompt (queued messages keep arriving meanwhile).
                try:
                    typed = input("Your player name: ").strip()
                except EOFError:
                    typed = ""
                self.name = typed or "Player"
            if self.auto_create:
                if not self.name:
                    self.name = "Player1"
                self._create_room()
                msg = self._wait_for(RESPONSE_TYPES, timeout=10.0)
                if msg is None or msg["type"] != "room_created":
                    self.print("Failed to create a room.")
                    return 1
                self._store_credentials(msg["payload"])
                self.print(f"Joined room {self.room_code} as {self.name}.")
            else:
                if self.room_code_file and not self.room_code:
                    self.print("Waiting for the host client to create a room...")
                    code = self._wait_for_room_code_file()
                    if code:
                        self.room_code = code
                    else:
                        self.print("Timed out waiting for a room code.")
                        return 1
                if self.room_code:
                    if not self.name:
                        self.name = "Player"
                    self._join_room(self.room_code)
                    msg = self._wait_for(RESPONSE_TYPES, timeout=10.0)
                    if msg is None or msg["type"] not in ("room_joined", "session_restored"):
                        detail = (msg["payload"].get("message")
                                  if msg and msg["type"] == "error" else "no response")
                        self.print(f"Failed to join room {self.room_code}: {detail}")
                        return 1
                    self._store_credentials(msg["payload"])
                    self.print(f"Joined room {self.room_code} as {self.name}.")
                else:
                    self.print("No room yet. Type 'help' for commands "
                               "(create / join <CODE>).")

        self._drain_pending()
        threading.Thread(target=self._input_loop, daemon=True,
                         name="mafia-stdin").start()
        self.print("Type 'help' for commands. Plain text sends chat while in a room.")
        self._prompt()

        while not self._quit:
            self._drain_pending()
            if self._quit:
                break
            if (self.in_room and self._credentials and self._reconnect_at
                    and time.monotonic() >= self._reconnect_at):
                self._try_reconnect()
                continue
            try:
                line = self._input_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            self._handle_command(line)
            if not self._quit:
                self._prompt()
        return 0


def run_client(host: str, port: int, name=None, room_code=None,
               auto_create: bool = False, room_code_file=None,
               lang: str = "en") -> int:
    app = ClientApp(host, port, name=name, room_code=room_code,
                    auto_create=auto_create, room_code_file=room_code_file,
                    lang=lang)
    return app.run()
