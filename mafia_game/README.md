# Mafia — Multiplayer Terminal Game

A complete, playable multiplayer Mafia social-deduction game in pure
Python 3.11+ (standard library only), with a terminal (CLI) interface.
One authoritative TCP server owns all game state; each player runs an
independent client process in its own terminal.

## Quick start

Requires only Python 3.11 or newer — no packages to install for play.

**1. Start the server** (one terminal, leave it running):

```
python main.py server
```

**2. Start one client per player** (a separate terminal/window each):

```
python main.py client --name Alex
python main.py client --name Sam
```

**3. Play:**

- In Alex's client: `create` — a 6-letter room code is shown.
- In every other client: `join <CODE>`.
- Alex (the host) types `start` when everyone is in.

To see every command at any time:

```
python main.py help
python main.py help client
```

## Testing mode (multiple players on one computer)

```
python main.py test --players 5
```

This starts a server on 127.0.0.1 (free port by default) and opens 5
real, independent client windows (`Player1` … `Player5`). Player1
auto-creates the room and is the host — type `start` in that window once
everyone has joined. No bots or fake players: each window is a genuine
client process with its own connection and session, using the same
server and engine as normal multiplayer. Close all client windows (or
Ctrl+C the launcher) to stop. `--player 5` also works; 4–16 players.

## Commands

### Entry point

| Command | Meaning |
|---|---|
| `python main.py help` | List all commands with explanations |
| `python main.py server [--host H] [--port P]` | Start the server |
| `python main.py client [--host H] [--port P] [--name N] [--room CODE]` | Start one player client |
| `python main.py test --players N [--port P]` | Server + N client windows |

### In the client (`mafia>` prompt, type `help` there too)

| Command | Meaning |
|---|---|
| `name <name>` | Set your player name (before joining) |
| `create` | Create a room (you are the host) |
| `join <CODE>` | Join a room by its code |
| `start` | Host only: deal roles and start |
| `vote <seat#>` | Night (Mafia) / Voting: vote a player (seat number, name, or id) |
| `say <text>` | Chat. During the Day you can also just type plain text |
| `tie <rule>` | Host+lobby: `no_elimination` \| `runoff` \| `random_elimination` |
| `mafia <n\|auto>` | Host+lobby: set the number of Mafia (`auto` = 1 per 4 players) |
| `night-time <s>` / `day-time <s>` / `vote-time <s>` | Host+lobby: phase lengths |
| `restart` | Host, after game over: back to the lobby for a rematch |
| `leave` | Leave the room (stay connected to the server) |
| `players` | Re-show the player list |
| `quit` | Close this client |

## Rules implemented

- **Roles:** defined in one place in `game/roles.py` — edit that registry
  to tweak/add roles. Default setup: Mafia (≈1 per 4 players), Seer from
  6 players, Doctor from 8 players, Civilians fill the rest. Mafia know
  each other; the Doctor protects one player each night; the Seer learns
  one player's team each night. Roles are assigned secretly by the server
  and shown only to their owner. Each role's name/description/instruction
  texts live in the registry in English and Indonesian; clients pick a
  language with `--lang en|id` (CLI) or the app toggle, and the server
  sends role texts in that player's language.
- **Phases:** Lobby → Role reveal → Night → Day → Voting → Night …
  until someone wins. Timers are enforced by the server (a phase ends
  early when every required vote is in).
- **Night:** Living Mafia privately coordinate in Mafia-only chat and
  collectively pick one living non-Mafia player, who is eliminated.
- **Day:** Everyone discusses the previous night over public chat.
- **Voting:** Living players vote for one living player. Self-voting
  and voting twice are rejected by the server. The eliminated player's
  role is revealed.
- **Ties** are resolved by the host-chosen rule: nobody is eliminated,
  a runoff restricted to the tied players (a second tie eliminates
  nobody), or a random elimination among the tied.
- **Victory** is checked after every elimination: Civilians win when
  all Mafia are gone; Mafia win when living Mafia ≥ living Civilians.
- **Disconnected players** keep their seat: reconnecting
  (`python main.py client --room CODE`) — or automatically after a
  dropped connection — resumes the same player, role, and room using a
  private session token.

## Android client

A native Android app (Kotlin/Jetpack Compose) lives in
`C:\mafia_android` and connects to this same server over TCP — phone
and terminal players can share a room. Start the server as above, then
in the app enter this PC's LAN IP (from `ipconfig`), port `5000`, a
player name, and create/join a room. The protocol is unchanged; the
server additionally sends two additive public fields the app uses:
`elimination_history` and vote-progress counts (`votes_cast`,
`eligible_voter_count`). See `C:\mafia_android\README.md`.

## Networking

TCP with 4-byte length-prefixed JSON frames (`networking/protocol.py`),
one thread per client on the server, a timer thread for phase expiry,
and a reader thread + queues on the client so the terminal never
blocks. The server re-validates every action (room membership, phase,
role, alive, vote rules) and only ever sends each client a sanitised
view of the game — clients cannot determine outcomes.

## Project layout

```
main.py                  server / client / test / help entry point
config.py                ports, limits, per-room rule defaults
test_launcher.py         `test` mode: spawns server + client processes
game/                    pure authoritative logic (no sockets/terminal I/O)
  engine.py  room.py  player.py  roles.py  phases.py  voting.py
networking/              TCP transport + JSON framing
  protocol.py  server_network.py  client_network.py
cli/                     terminal presentation
  client_app.py  display.py
tests/                   pytest unit + integration tests
```

## Running the tests

```
pip install -r requirements.txt
python -m pytest
```

The suite covers room creation/joining and code uniqueness, role
assignment and privacy (engine and over the wire), night and day
decisions, duplicate/self-vote rejection, all tie rules, both victory
conditions, disconnection/reconnection, restart, protocol framing
(fragmented and coalesced messages), multiple simultaneous
connections, session isolation, a full game over real sockets with
independent clients, and the `help` CLI.
