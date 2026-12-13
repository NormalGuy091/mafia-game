# Mafia — Multiplayer Game (Python + Android)

A complete multiplayer Mafia social-deduction game:

- **`mafia_game/`** — authoritative Python TCP server, terminal (CLI)
  clients, and the game engine (roles, phases, voting, victory,
  reconnection). Pure Python 3.11+ standard library.
- **`mafia_android/`** — native Android client (Kotlin + Jetpack
  Compose) that plays in the same rooms as the CLI clients.

Start the server from `mafia_game/`:

```
python main.py server
python main.py client            # terminal players
python main.py test --players 5  # testing mode: server + 5 CLI windows
```

Android players open the app (built from `mafia_android/`), enter this
PC's LAN IP and port `5000`, then create or join a room. Windows/macOS
terminal clients and Android phones can play in the same game.

See `mafia_game/README.md` and `mafia_android/README.md` for details.
