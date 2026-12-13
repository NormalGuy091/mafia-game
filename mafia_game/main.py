"""Mafia game entry point: server / client / test / help.

    python main.py server [--host H] [--port P]
    python main.py client [--host H] [--port P] [--name N] [--room CODE]
    python main.py test   --players N
    python main.py help [server|client|test]

Heavy imports (networking, CLI) are lazy so that ``help`` works on any
machine, even before dependencies are installed or with no display.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import (DEFAULT_CLIENT_HOST, DEFAULT_PORT, DEFAULT_SERVER_HOST,
                    MAX_PLAYERS, MIN_PLAYERS)

HELP_TEXT = """\
MAFIA GAME - commands

Usage:
  python main.py <command> [options]

Commands:
  server   Start the game server (run this first, in its own terminal).
             --host HOST   Bind address (default: 0.0.0.0)
             --port PORT   Port (default: 5000)

  client   Open a terminal client for one player (one process = one player).
             --host HOST   Server address (default: 127.0.0.1)
             --port PORT   Server port (default: 5000)
             --name NAME   Player name (default: prompted)
             --lang LANG   Language for role texts: en | id (default: en)
             --room CODE   Room code to join automatically
             --auto-create (internal, used by `test`) create a room
             --room-code-file PATH (internal, used by `test`) read the
                                room code from a file and auto-join

  test     Testing mode: start a server and open multiple client windows.
             --players N   Number of independent clients (default: 5,
                           min: 4, max: 16; `--player` also works)
             --port PORT   Port for the spawned server (default: free port)

  help     Show this help. Optionally: help server | client | test

Examples:
  python main.py server
  python main.py client --host 192.168.1.10 --name Alex
  python main.py test --players 5
  python main.py help client
"""

TOPIC_HELP = {
    "server": """\
server - start the authoritative game server

Usage:
  python main.py server [--host HOST] [--port PORT]

The server owns all game state: rooms, roles, phases, votes and victory.
Start it once, then start one `client` per player (each in its own
terminal). Leave it running for the whole game; Ctrl+C stops it.
""",
    "client": """\
client - open a terminal window for one player

Usage:
  python main.py client [--host HOST] [--port PORT] [--name NAME]
                        [--room CODE]

Each client process is one independent player with its own connection
and session. Run as many terminals as players on one or more machines.

In-client commands (type them at the mafia> prompt; see `help` inside
the client for the full list):
  name <name>     set your name (before joining)
  create          create a room; you become the host
  join <CODE>     join a room by its code
  start           (host, lobby) start the game
  vote <#>        vote during Night (Mafia) / Voting phases
  say <text>      chat (or just type text during the Day)
  tie <rule>      (host, lobby) no_elimination | runoff | random_elimination
  mafia <n|auto>  (host, lobby) set how many Mafia there are
  restart         (host, after game over) back to the lobby
  leave / quit    leave the room / close the client
""",
    "test": """\
test - testing mode launcher

Usage:
  python main.py test [--players N] [--port PORT]

Starts a server subprocess on 127.0.0.1 and opens N real client
windows (Player1..PlayerN), each an independent `main.py client`
process. Player1 auto-creates a room and is the host; the others
auto-join it. No fake/bot players. Close every client window (or
Ctrl+C the launcher) to stop.

  --players N   number of clients (default 5, range 4..16)
  --port PORT   port for the spawned server (default: a free port)
""",
    "help": HELP_TEXT,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py", add_help=True,
        description="Multiplayer Mafia (terminal game). "
                    "Run `python main.py help` for the full command list.")
    sub = parser.add_subparsers(dest="command")

    p_server = sub.add_parser("server", help="start the game server")
    p_server.add_argument("--host", default=DEFAULT_SERVER_HOST,
                          help=f"bind address (default: {DEFAULT_SERVER_HOST})")
    p_server.add_argument("--port", type=int, default=DEFAULT_PORT,
                          help=f"port (default: {DEFAULT_PORT})")

    p_client = sub.add_parser("client", help="open a client for one player")
    p_client.add_argument("--host", default=DEFAULT_CLIENT_HOST,
                          help=f"server address (default: {DEFAULT_CLIENT_HOST})")
    p_client.add_argument("--port", type=int, default=DEFAULT_PORT,
                          help=f"server port (default: {DEFAULT_PORT})")
    p_client.add_argument("--name", default=None, help="player name")
    p_client.add_argument("--lang", default="en", choices=["en", "id"],
                          help="language for server-sent role texts (default: en)")
    p_client.add_argument("--room", dest="room_code", default=None,
                          help="room code to join automatically")
    p_client.add_argument("--auto-create", action="store_true",
                          help="(internal, used by `test`) create a room on start")
    p_client.add_argument("--room-code-file", default=None,
                          help="(internal, used by `test`) read room code from file")
    p_client.set_defaults(
        epilog="Inside the client, type `help` for in-game commands.")

    p_test = sub.add_parser("test", help="open a server + multiple clients")
    p_test.add_argument("--players", "--player", dest="players", type=int,
                        default=5,
                        help=f"number of clients (default: 5, {MIN_PLAYERS}..{MAX_PLAYERS})")
    p_test.add_argument("--port", type=int, default=None,
                        help="port for the spawned server (default: free port)")

    p_help = sub.add_parser("help", help="show help (optionally for a command)")
    p_help.add_argument("topic", nargs="?", default=None,
                        choices=["server", "client", "test", "help"],
                        help="command to show help for")
    return parser


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(HELP_TEXT, file=sys.stderr)
        return 2
    if argv[0] == "help":
        topic = argv[1] if len(argv) > 1 else None
        if topic is not None and topic not in TOPIC_HELP:
            print(f"Unknown help topic: {topic}\n", file=sys.stderr)
            print(HELP_TEXT, file=sys.stderr)
            return 2
        print(TOPIC_HELP.get(topic, HELP_TEXT))
        return 0

    parser = build_parser()
    args = parser.parse_args(argv)  # argparse handles --help / bad input

    if args.command == "help":
        print(TOPIC_HELP.get(args.topic, HELP_TEXT))
        return 0
    if args.command == "server":
        from networking.server_network import run_server
        return run_server(args.host, args.port)
    if args.command == "client":
        from cli.client_app import run_client
        return run_client(args.host, args.port, name=args.name,
                          room_code=args.room_code, lang=args.lang,
                          auto_create=args.auto_create,
                          room_code_file=args.room_code_file)
    if args.command == "test":
        from test_launcher import run_test_mode
        return run_test_mode(players=args.players, port=args.port)

    if args.command is None:
        print(HELP_TEXT, file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
