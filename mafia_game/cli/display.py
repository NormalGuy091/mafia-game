"""Pure rendering of server state into terminal lines (unit-testable)."""

from typing import List, Optional


def _players_by_id(state: dict) -> dict:
    return {p["player_id"]: p for p in state["public"]["players"]}


def _name(state: dict, player_id: Optional[str]) -> str:
    if not player_id:
        return "?"
    player = _players_by_id(state).get(player_id)
    return player["name"] if player else "?"


def _role_def(public: dict, role: Optional[str]) -> dict:
    return (public.get("role_definitions") or {}).get(role or "", {})


def _role_label(public: dict, role: Optional[str]) -> str:
    if not role:
        return "?"
    return _role_def(public, role).get("name") or role


def render_state(payload: dict) -> List[str]:
    public = payload["public"]
    private = payload.get("private", {})
    my_id = private.get("player_id")
    lines = []
    header = (f"=== Room {public['room_code']} | {public['phase_label']}")
    if public.get("seconds_remaining") is not None:
        header += f" (ends in {public['seconds_remaining']}s)"
    header += " ==="
    if public.get("runoff_active"):
        header += "  [RUNOFF VOTE]"
    lines.append(header)

    lines.append("Players:")
    for p in public["players"]:
        tags = []
        if p["player_id"] == my_id:
            tags.append("you")
        if p["is_host"]:
            tags.append("HOST")
        status = "alive" if p["alive"] else "dead"
        if not p["connected"]:
            status += ", disconnected"
        role = p.get("role")
        suffix = f" ({_role_label(public, role)})" if role else ""
        tag_text = f" [{', '.join(tags)}]" if tags else ""
        lines.append(f"  {p['seat']}. {p['name']}{tag_text} - {status}{suffix}")
    lines.append(f"Alive: {public['alive_count']} / {public['player_count']}")

    last = public.get("last_elimination")
    if last:
        role_label = _role_label(public, last.get("role"))
        if last.get("eliminated"):
            cause = "at night" if last.get("cause") == "night" else "by vote"
            lines.append(
                f"Last elimination: {last.get('name')} ({role_label}) "
                f"was eliminated {cause}.")
        elif last.get("reason") == "protected":
            lines.append(
                f"Last night: {last.get('name')} ({role_label}) was attacked "
                f"but survived!")
    elif public["phase"] in ("day", "voting"):
        lines.append("Last night: nobody was eliminated.")

    if public["phase"] == "lobby":
        lines.append("Waiting in lobby. The host starts the game with: start")
    elif public["phase"] == "role_reveal":
        lines.append("Roles are being revealed...")
    elif public["phase"] == "night":
        my_def = _role_def(public, private.get("your_role"))
        if private.get("can_vote") and private.get("is_alive"):
            instruction = my_def.get("night_instruction") or "choose a target"
            lines.append(f"Night: {instruction} with: vote <number>")
        else:
            lines.append("Night falls. Players without a night action wait...")
    elif public["phase"] == "day":
        lines.append("Day discussion. Just type to chat, or: say <text>")
    elif public["phase"] == "voting":
        if private.get("is_alive"):
            lines.append("Vote someone out with: vote <number>")
        else:
            lines.append("You are dead and spectate. Living players are voting.")
    elif public["phase"] == "game_over":
        winner = public.get("winner") or "?"
        lines.append(f"Game over! {winner.upper()} WIN.")

    role = private.get("your_role")
    if role:
        definition = _role_def(public, role)
        label = (definition.get("name") or role).upper()
        teammates = private.get("mafia_teammates") or []
        if teammates:
            names = ", ".join(_name(payload, pid) for pid in teammates)
            lines.append(f"Your role: {label}. Fellow Mafia: {names}")
        else:
            lines.append(f"Your role: {label}.")
        if definition.get("description"):
            lines.append(definition["description"])
        result = private.get("investigation_result")
        if result:
            target = _name(payload, result.get("player_id"))
            team = result.get("team")
            verdict = "with the Mafia" if team == "mafia" else "not with the Mafia"
            lines.append(f"Investigation: {target} is {verdict}.")
        if private.get("you_voted"):
            lines.append("You have voted.")
    return lines


def render_chat(message: dict) -> List[str]:
    channel = message.get("channel", "public")
    prefix = "[mafia chat]" if channel == "mafia" else "[chat]"
    return [f"{prefix} {message.get('sender_name', '?')}: {message.get('text', '')}"]


def resolve_target(token: str, payload: dict) -> Optional[str]:
    """Resolve a CLI vote target: seat number, exact/prefix name, or id prefix."""
    if payload is None:
        return None
    token = (token or "").strip()
    if not token:
        return None
    players = payload["public"]["players"]
    if token.isdigit():
        seat = int(token)
        for p in players:
            if p["seat"] == seat:
                return p["player_id"]
        return None
    lowered = token.casefold()
    named = [p for p in players if p["name"].casefold() == lowered]
    if len(named) == 1:
        return named[0]["player_id"]
    prefixed = [p for p in players if p["name"].casefold().startswith(lowered)]
    if len(prefixed) == 1:
        return prefixed[0]["player_id"]
    by_id = [p for p in players if p["player_id"].startswith(token)]
    if len(by_id) == 1:
        return by_id[0]["player_id"]
    return None
