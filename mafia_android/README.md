# Mafia — Android Client

Native Android client (Kotlin + Jetpack Compose + Material 3) for the
Python Mafia server in `C:\mafia_game`. The Python server is the single
authority for all game logic; this app only sends intents (create/join,
vote, chat, host settings) and renders the server's per-player state
views. Android and terminal (CLI) clients can play in the same room.

> The game engine was **not** rewritten in Kotlin — no rules, role
> assignment, or victory logic exists on the client.

## Architecture

```
app/src/main/java/com/mafia/game/
├── MainActivity.kt                  Compose entry point, error banner, screen switch
├── data/
│   ├── GameSocket.kt                Async TCP client: reader coroutine, mutex writer,
│   │                                packet flow, auto-reconnect with backoff
│   ├── SessionStore.kt              DataStore settings + Keystore AES-GCM-encrypted
│   │                                session token (never logged)
│   ├── protocol/Protocol.kt         4-byte big-endian length-prefixed JSON framing,
│   │                                byte-for-byte compatible with Python
│   │                                networking/protocol.py (64 KB max frame)
│   └── model/Models.kt              DTOs mirroring Python game/engine.py state_for():
│                                    public state, private state, chat, session, errors
├── viewmodel/GameViewModel.kt       Owns socket + session; exposes one UiState flow;
│                                    restores previous sessions on launch
└── ui/
    ├── theme/Theme.kt               Dark Mafia palette (near-black, crimson, gold)
    ├── menu/MenuScreen.kt           Name + server IP/port, create/join room
    ├── game/GameScreen.kt           Lobby (host settings), role reveal, night
    │                                (Mafia vote + private chat), day chat,
    │                                voting (progress + cutoff), game over
    │                                (roles + elimination history + restart)
    └── components/Components.kt     Player cards, countdown chip, banners
```

## Languages

The **EN | ID toggle (top-right)** switches the app UI instantly
(`values/strings.xml` + `values-in/strings.xml`, from the translated
`id.json`) and tells the server your language (`set_language`). Role
texts are **not** in the app: the server's role registry sends names,
descriptions and night instructions in your language, so new roles work
in both languages with no app update. Doctor (protect) and Seer
(investigate) act at night via the server's `night_action` field; the
Seer's result arrives as `investigation_result`.

State mapping highlights (server → UI):

- `state_update.public.phase` drives screen routing; `phase_label`,
  `seconds_remaining` (counted down locally between broadcasts),
  `players` (role present only when revealed by the server).
- `state_update.private` drives private UI: `your_role`,
  `mafia_teammates` (Mafia only), `valid_target_ids`, `you_voted`,
  `chat_channel`. Civilians never receive Mafia information.
- `chat_message` channels: `public` (day/lobby) and `mafia` (night,
  Mafia recipients only — enforced by the server).
- Additive, backward-compatible server fields used by this client:
  `public.elimination_history`, `public.votes_cast`,
  `public.eligible_voter_count`. Older CLI clients ignore them.

## Build & install

Requirements: JDK 17+ and the Android SDK (platform 36). No Android
Studio is required — everything builds from the command line:

```
cd C:\mafia_android
.\gradlew.bat testDebugUnitTest assembleDebug
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

The project is a standard Gradle project and opens directly in
Android Studio if desired. `local.properties` (SDK path) is
machine-specific; create it if missing:

```
sdk.dir=C\:\\path\\to\\Android\\Sdk
```

Verified on a physical phone (Android 17) over USB for installs and
Wi-Fi for gameplay. Emulator: use `10.0.2.2` as the server IP.

## Playing (local network)

1. On the PC (same Wi-Fi as the phone), start the server — stay on this
   terminal while playing:

   ```
   cd C:\mafia_game
   python main.py server            # listens on 0.0.0.0:5000
   ```

   Allow Python through the Windows Firewall if prompted. Find the
   PC's IPv4 address with `ipconfig` (e.g. `192.168.1.136`).

2. On the phone, open **Mafia**, enter your name, the PC's IP and port
   `5000`, then **Create room** (you are host) or **Join room** with a
   friend's 6-letter code.

3. The host configures Mafia count / timers / tie rule in the lobby
   and taps **Start game**. Roles are dealt privately; play proceeds
   through night → day → voting until someone wins.

4. Terminal clients (`python main.py client` in `C:\mafia_game`) can
   join the same room with the code — mixed Android/CLI games work.

If the connection drops (Wi-Fi hiccup, app backgrounded), the app
reconnects automatically with its saved session token and resumes the
same seat and role. Leaving a room or finishing a game is always
available from the in-game **Leave** button.

## Testing

- **Unit tests** (framing with 1-byte fragmented reads, coalesced
  frames, oversized-frame rejection, DTO decoding against Python-shaped
  golden payloads): `.\gradlew.bat testDebugUnitTest`
- **Python server regression suite** (unchanged protocol; additive
  fields covered): `python -m pytest` in `C:\mafia_game`
- **Verified end-to-end on hardware:** phone + three CLI clients in one
  room (create/join → lobby sync → role reveal → night → day → voting),
  plus session restore after app restart.
