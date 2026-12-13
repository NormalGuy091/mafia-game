"""The authoritative Mafia game engine.

The server owns every outcome. Clients only send intents (join, vote,
chat); this module validates each one against the current room/phase and
is the sole source of public and private state views.
"""

import random
import secrets
import threading
import time
from typing import Dict, List, Optional, Tuple

from config import (HOST_MIN_PHASE_SECONDS, ROOM_CODE_ALPHABET,
                    ROOM_CODE_LENGTH, GameConfig, validate_config_updates)
from . import voting
from .phases import Phase
from .player import PlayerError
from .roles import (Role, assign_roles, get_role_def, localized_definitions,
                    normalize_lang, role_counts_for, team_of)
from .room import Room, RoomError


class GameError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _err(code: str, message: str) -> GameError:
    return GameError(code, message)


class GameEngine:
    def __init__(self, rng: Optional[random.Random] = None):
        self._rooms: Dict[str, Room] = {}
        self._lock = threading.RLock()
        self._rng = rng or random.Random()
        self._room_counter = 0

    # -- room codes --------------------------------------------------------
    def _new_room_code(self) -> str:
        while True:
            code = "".join(self._rng.choice(ROOM_CODE_ALPHABET)
                           for _ in range(ROOM_CODE_LENGTH))
            if code not in self._rooms:
                return code

    def _get_room(self, room_code: str) -> Room:
        if not isinstance(room_code, str):
            raise _err("INVALID_ROOM", "room code must be text")
        room = self._rooms.get(room_code.strip().upper())
        if room is None:
            raise _err("ROOM_NOT_FOUND", f"no room with code {room_code.strip().upper()!r}")
        return room

    # -- membership --------------------------------------------------------
    def create_room(self, name: str, config: Optional[dict] = None,
                    lang: str = "en") -> Tuple[Room, object]:
        with self._lock:
            cfg = GameConfig()
            if config:
                try:
                    updates = validate_config_updates(config)
                except ValueError as exc:
                    raise _err("INVALID_CONFIG", str(exc))
                for key, value in updates.items():
                    setattr(cfg, key, value)
            code = self._new_room_code()
            room = Room(room_code=code, host_id="", config=cfg)
            try:
                player = room.add_player(name)
            except (RoomError, PlayerError) as exc:
                raise _err("INVALID_NAME", str(exc))
            player.lang = normalize_lang(lang)
            room.host_id = player.player_id
            self._rooms[code] = room
            self._room_counter += 1
            return room, player

    def join_room(self, room_code: str, name: str,
                  lang: str = "en") -> Tuple[Room, object]:
        with self._lock:
            room = self._get_room(room_code)
            if room.phase is not Phase.LOBBY:
                raise _err("GAME_IN_PROGRESS",
                           "this game has already started; you cannot join now")
            try:
                player = room.add_player(name)
            except RoomError as exc:
                raise _err("ROOM_FULL_OR_NAME_TAKEN", str(exc))
            except PlayerError as exc:
                raise _err("INVALID_NAME", str(exc))
            player.lang = normalize_lang(lang)
            return room, player

    def reconnect(self, room_code: str, player_id: str, token: str,
                  lang: Optional[str] = None) -> Tuple[Room, object]:
        with self._lock:
            room = self._get_room(room_code)
            player = room.players.get(player_id or "")
            if (player is None or not isinstance(token, str)
                    or not secrets.compare_digest(player.session_token, token)):
                raise _err("UNAUTHORIZED", "invalid session credentials")
            player.connected = True
            if lang is not None:
                player.lang = normalize_lang(lang)
            room.ensure_host()
            return room, player

    def set_language(self, room_code: str, player_id: str, lang: str) -> Room:
        with self._lock:
            room = self._get_room(room_code)
            player = self._require_player(room, player_id)
            player.lang = normalize_lang(lang)
            return room

    def disconnect(self, room_code: str, player_id: str) -> Optional[Room]:
        with self._lock:
            room = self._rooms.get((room_code or "").upper())
            if room is None:
                return None
            player = room.players.get(player_id or "")
            if player is not None:
                player.connected = False
                room.ensure_host()
            return room

    def leave_room(self, room_code: str, player_id: str) -> Optional[Room]:
        """Lobby seats are freed; in-game seats stay reserved for reconnect."""
        with self._lock:
            room = self._get_room(room_code)
            player = room.get(player_id) if player_id in room.players else None
            if player is None:
                raise _err("UNAUTHORIZED", "player not in room")
            if room.phase is Phase.LOBBY:
                room.remove_player(player_id)
                if not room.players:
                    del self._rooms[room.room_code]
                    return None
            else:
                player.connected = False
                room.ensure_host()
            return room

    # -- lobby settings / start -------------------------------------------
    def set_config(self, room_code: str, player_id: str, updates: dict) -> Room:
        with self._lock:
            room = self._get_room(room_code)
            self._require_player(room, player_id)
            if room.phase is not Phase.LOBBY:
                raise _err("WRONG_PHASE", "settings can only change in the lobby")
            if room.host_id != player_id:
                raise _err("NOT_HOST", "only the host can change settings")
            try:
                clean = validate_config_updates(
                    updates or {}, player_count=len(room.players),
                    min_phase_seconds=HOST_MIN_PHASE_SECONDS)
            except ValueError as exc:
                raise _err("INVALID_CONFIG", str(exc))
            for key, value in clean.items():
                setattr(room.config, key, value)
            return room

    def start_game(self, room_code: str, player_id: str) -> Room:
        with self._lock:
            room = self._get_room(room_code)
            self._require_player(room, player_id)
            if room.phase is not Phase.LOBBY:
                raise _err("WRONG_PHASE", "the game has already started")
            if room.host_id != player_id:
                raise _err("NOT_HOST", "only the host can start the game")
            # Drop stale disconnected lobby seats so a vanished guest
            # cannot block the start; the rest can still reconnect.
            connected = [p for p in room.ordered_players() if p.connected]
            if len(connected) < room.config.min_players:
                raise _err("NOT_ENOUGH_PLAYERS",
                           f"need at least {room.config.min_players} connected "
                           f"players to start (have {len(connected)})")
            for stale in [p for p in room.ordered_players() if not p.connected]:
                room.remove_player(stale.player_id)
            room.ensure_host()
            if room.host_id != player_id:
                raise _err("NOT_HOST", "only the host can start the game")
            count = len(room.players)
            if count < room.config.min_players:
                raise _err("NOT_ENOUGH_PLAYERS",
                           f"need at least {room.config.min_players} players")
            if count > room.config.max_players:
                raise _err("TOO_MANY_PLAYERS", "room has too many players")
            try:
                counts = role_counts_for(count, room.config.mafia_count,
                                         room.config.role_counts)
            except ValueError as exc:
                raise _err("INVALID_CONFIG", str(exc))
            roles = assign_roles([p.player_id for p in room.ordered_players()],
                                 rng=self._rng, counts=counts)
            for pid, role in roles.items():
                room.players[pid].role = role
                room.players[pid].alive = True
            room.clear_votes()
            room.investigation_results.clear()
            room.winner = None
            room.last_elimination = None
            room.elimination_history = []
            room.set_phase(Phase.ROLE_REVEAL, room.config.role_reveal_seconds)
            return room

    def restart_game(self, room_code: str, player_id: str) -> Room:
        with self._lock:
            room = self._get_room(room_code)
            self._require_player(room, player_id)
            if room.phase is not Phase.GAME_OVER:
                raise _err("WRONG_PHASE", "a game can only be restarted after it ends")
            if room.host_id != player_id:
                raise _err("NOT_HOST", "only the host can restart the game")
            room.reset_match()
            return room

    # -- actions ------------------------------------------------------------
    def cast_vote(self, room_code: str, player_id: str, target_id: str) -> Room:
        """One vote entry point; the server/engine decides night vs day."""
        with self._lock:
            self.expire_room(room_code)
            room = self._get_room(room_code)
            voter = self._require_player(room, player_id)
            if room.phase is Phase.NIGHT:
                if not voter.alive:
                    raise _err("DEAD", "dead players cannot act at night")
                definition = get_role_def(voter.role)
                action = definition.night_action if definition else None
                if action is None:
                    raise _err("NO_NIGHT_ACTION",
                               "your role has no night action; you sleep through the night")
                if voter.player_id in room.night_actions:
                    raise _err("INVALID_VOTE",
                               "you have already acted tonight; duplicate actions are not allowed")
                if action == "kill":
                    targets = [p.player_id for p in room.living_players()
                               if team_of(p.role) != "mafia"]
                elif action == "protect":
                    targets = [p.player_id for p in room.living_players()]
                else:  # reveal: anyone living except yourself
                    targets = [p.player_id for p in room.living_players()
                               if p.player_id != voter.player_id]
                if target_id not in targets:
                    raise _err("INVALID_VOTE", "that player is not a valid night target")
                room.night_actions[voter.player_id] = {
                    "action": action, "target_id": target_id}
                if action == "kill":
                    room.night_votes[voter.player_id] = target_id
                elif action == "reveal":
                    target = room.players[target_id]
                    room.investigation_results[voter.player_id] = {
                        "player_id": target.player_id,
                        "team": team_of(target.role),
                    }
                if all(p.player_id in room.night_actions
                       for p in self._night_actors(room)):
                    self._resolve_night(room)
            elif room.phase is Phase.VOTING:
                if not voter.alive:
                    raise _err("DEAD", "dead players cannot vote")
                targets = self._day_vote_targets(room)
                try:
                    voting.record_vote(room.day_votes, voter.player_id, target_id,
                                       [p.player_id for p in room.living_players()],
                                       targets)
                except voting.VoteError as exc:
                    raise _err("INVALID_VOTE", str(exc))
                if all(p.player_id in room.day_votes for p in room.living_players()):
                    self._resolve_day_vote(room)
            else:
                raise _err("WRONG_PHASE", f"cannot vote during {room.phase.label}")
            return room

    def chat(self, room_code: str, player_id: str, text: str) -> Tuple[Room, dict]:
        with self._lock:
            self.expire_room(room_code)
            room = self._get_room(room_code)
            sender = self._require_player(room, player_id)
            if not isinstance(text, str):
                raise _err("INVALID_CHAT", "chat text must be text")
            text = " ".join(text.split()).strip()[:300]
            if not text:
                raise _err("INVALID_CHAT", "chat text must not be empty")
            if room.phase is Phase.NIGHT:
                if team_of(sender.role) != "mafia" or not sender.alive:
                    raise _err("CHAT_FORBIDDEN",
                               "civilians are asleep at night; Mafia chat is private")
                channel = "mafia"
            elif room.phase in (Phase.DAY, Phase.VOTING):
                if not sender.alive:
                    raise _err("CHAT_FORBIDDEN", "dead players cannot chat right now")
                channel = "public"
            else:  # lobby, role reveal, game over: open to everyone seated
                channel = "public"
            message = {
                "channel": channel,
                "sender_id": sender.player_id,
                "sender_name": sender.name,
                "text": text,
                "phase": room.phase.value,
                "timestamp": time.time(),
            }
            return room, message

    def chat_recipient_ids(self, room: Room, message: dict) -> List[str]:
        if message["channel"] == "mafia":
            return [p.player_id for p in room.ordered_players()
                    if team_of(p.role) == "mafia"]
        return [p.player_id for p in room.ordered_players()]

    @staticmethod
    def _night_actors(room: Room) -> List[object]:
        return [p for p in room.living_players()
                if (d := get_role_def(p.role)) is not None and d.night_action]

    # -- timers ---------------------------------------------------------------
    def expire_room(self, room_code: str) -> bool:
        """Advance a room if its phase deadline passed. Returns True if changed."""
        with self._lock:
            room = self._rooms.get((room_code or "").upper())
            if room is None or not room.phase_expired():
                return False
            self._advance(room)
            return True

    def expire_all(self) -> List[str]:
        changed = []
        with self._lock:
            for code in list(self._rooms):
                room = self._rooms[code]
                if room.phase_expired():
                    self._advance(room)
                    changed.append(code)
        return changed

    def _advance(self, room: Room) -> None:
        phase = room.phase
        if phase is Phase.ROLE_REVEAL:
            room.clear_votes()
            room.set_phase(Phase.NIGHT, room.config.night_seconds)
        elif phase is Phase.NIGHT:
            self._resolve_night(room)
        elif phase is Phase.DAY:
            room.day_votes.clear()
            room.runoff_active = False
            room.runoff_candidates = []
            room.set_phase(Phase.VOTING, room.config.voting_seconds)
        elif phase is Phase.VOTING:
            self._resolve_day_vote(room)

    # -- resolution -----------------------------------------------------------
    def _resolve_night(self, room: Room) -> None:
        outcome = voting.plurality_outcome(
            {v: t for v, t in room.night_votes.items()
             if room.living_by_id(v) is not None
             and team_of(room.players[v].role) == "mafia"})
        protected = {a["target_id"] for a in room.night_actions.values()
                     if a.get("action") == "protect"}
        room.night_votes.clear()
        room.night_actions.clear()
        if outcome.winner_id is not None and outcome.winner_id in protected:
            victim = room.players[outcome.winner_id]
            room.last_elimination = {
                "player_id": victim.player_id,
                "name": victim.name,
                "role": victim.role.value if victim.role else None,
                "eliminated": False,
                "cause": "night",
                "reason": "protected",
            }
        elif outcome.winner_id is not None:
            self._eliminate(room, outcome.winner_id, cause="night")
        else:
            room.last_elimination = self._no_elimination("night")
        if self._finish_if_won(room):
            return
        room.clear_votes()
        room.set_phase(Phase.DAY, room.config.day_seconds)

    def _resolve_day_vote(self, room: Room) -> None:
        valid = {p.player_id for p in room.living_players()}
        votes = {v: t for v, t in room.day_votes.items() if v in valid and t in valid}
        outcome = voting.plurality_outcome(votes)
        was_runoff = room.runoff_active
        room.day_votes.clear()

        if outcome.winner_id is not None:
            self._eliminate(room, outcome.winner_id, cause="vote")
            room.runoff_active = False
            room.runoff_candidates = []
            if self._finish_if_won(room):
                return
            self._enter_night(room)
            return

        if not outcome.tied_ids:
            room.last_elimination = self._no_elimination("vote")
            room.runoff_active = False
            room.runoff_candidates = []
            self._enter_night(room)
            return

        # Tied vote.
        if room.config.tie_rule == "runoff" and not was_runoff:
            room.runoff_active = True
            room.runoff_candidates = outcome.tied_ids
            room.set_phase(Phase.VOTING, room.config.voting_seconds)
            return
        if room.config.tie_rule == "random_elimination":
            winner = voting.break_tie(outcome.tied_ids, "random_elimination", self._rng)
            room.runoff_active = False
            room.runoff_candidates = []
            if winner is not None:
                self._eliminate(room, winner, cause="vote")
                if self._finish_if_won(room):
                    return
            else:
                room.last_elimination = self._no_elimination("vote")
            self._enter_night(room)
            return
        # no_elimination, or a runoff that tied again.
        room.last_elimination = self._no_elimination("vote")
        room.runoff_active = False
        room.runoff_candidates = []
        self._enter_night(room)

    def _enter_night(self, room: Room) -> None:
        room.day_votes.clear()
        room.night_votes.clear()
        room.night_actions.clear()
        room.set_phase(Phase.NIGHT, room.config.night_seconds)

    @staticmethod
    def _no_elimination(cause: str) -> dict:
        return {"player_id": None, "name": None, "role": None,
                "eliminated": False, "cause": cause, "reason": "no_elimination"}

    def _eliminate(self, room: Room, player_id: str, cause: str) -> None:
        victim = room.players[player_id]
        victim.alive = False
        room.last_elimination = {
            "player_id": victim.player_id,
            "name": victim.name,
            "role": victim.role.value if victim.role else None,
            "eliminated": True,
            "cause": cause,
            "reason": "eliminated",
        }
        room.elimination_history.append(dict(room.last_elimination))

    def check_victory(self, room: Room) -> Optional[str]:
        """Team-based: no Mafia left -> town wins; Mafia >= everyone else -> Mafia wins."""
        mafia_alive = len(room.living_mafia())
        others_alive = len(room.living_players()) - mafia_alive
        if mafia_alive == 0:
            return "civilian"
        if mafia_alive >= others_alive:
            return "mafia"
        return None

    def _finish_if_won(self, room: Room) -> bool:
        winner = self.check_victory(room)
        if winner is None:
            return False
        room.winner = winner
        room.clear_votes()
        room.set_phase(Phase.GAME_OVER)
        return True

    def _day_vote_targets(self, room: Room) -> List[str]:
        ids = [p.player_id for p in room.living_players()]
        if room.runoff_active:
            ids = [pid for pid in room.runoff_candidates if pid in ids]
        return ids

    # -- views (what the server is allowed to tell each client) --------------
    def _require_player(self, room: Room, player_id: str):
        player = room.players.get(player_id or "")
        if player is None:
            raise _err("UNAUTHORIZED", "player not in room")
        return player

    def room_codes(self) -> List[str]:
        with self._lock:
            return sorted(self._rooms)

    def get_room(self, room_code: str) -> Room:
        with self._lock:
            return self._get_room(room_code)

    def state_for(self, room: Room, viewer_id: str) -> dict:
        viewer = room.players[viewer_id]
        game_over = room.phase is Phase.GAME_OVER
        started = room.phase is not Phase.LOBBY
        public_players = []
        for idx, p in enumerate(room.ordered_players(), start=1):
            entry = p.to_public_dict(reveal_role=game_over or not p.alive)
            entry["seat"] = idx
            public_players.append(entry)

        viewer_def = get_role_def(viewer.role) if started else None
        private = {
            "player_id": viewer.player_id,
            "your_name": viewer.name,
            "your_role": viewer.role.value if (started and viewer.role) else None,
            "is_alive": viewer.alive,
            "is_host": viewer.player_id == room.host_id,
            "mafia_teammates": [],
            "can_vote": False,
            "valid_target_ids": [],
            "you_voted": False,
            "chat_channel": None,
            "night_action": viewer_def.night_action if viewer_def else None,
            "investigation_result": (
                dict(room.investigation_results[viewer.player_id])
                if viewer.player_id in room.investigation_results else None),
        }
        if viewer_def is not None and viewer_def.team == "mafia":
            private["mafia_teammates"] = [
                p.player_id for p in room.ordered_players()
                if team_of(p.role) == "mafia" and p.player_id != viewer.player_id]
        if room.phase is Phase.NIGHT and viewer.alive and viewer_def is not None \
                and viewer_def.night_action:
            private["can_vote"] = True
            if viewer_def.night_action == "kill":
                private["valid_target_ids"] = [
                    p.player_id for p in room.living_players()
                    if team_of(p.role) != "mafia"]
                private["chat_channel"] = "mafia"
            elif viewer_def.night_action == "protect":
                private["valid_target_ids"] = [
                    p.player_id for p in room.living_players()]
            else:  # reveal
                private["valid_target_ids"] = [
                    p.player_id for p in room.living_players()
                    if p.player_id != viewer.player_id]
            private["you_voted"] = viewer.player_id in room.night_actions
        elif room.phase is Phase.VOTING and viewer.alive:
            private["can_vote"] = True
            private["valid_target_ids"] = [
                pid for pid in self._day_vote_targets(room)
                if pid != viewer.player_id]
            private["you_voted"] = viewer.player_id in room.day_votes
            private["chat_channel"] = "public"
        elif room.phase in (Phase.DAY,) and viewer.alive:
            private["chat_channel"] = "public"
        elif room.phase in (Phase.LOBBY, Phase.ROLE_REVEAL, Phase.GAME_OVER):
            private["chat_channel"] = "public"

        # Role setup for display: counts actually dealt once the game has
        # started, otherwise the counts this player count would use.
        if started:
            dealt_counts: Dict[str, int] = {}
            for p in room.ordered_players():
                if p.role is not None:
                    dealt_counts[p.role.value] = dealt_counts.get(p.role.value, 0) + 1
        else:
            try:
                dealt_counts = role_counts_for(len(room.players),
                                               room.config.mafia_count,
                                               room.config.role_counts)
            except ValueError:
                dealt_counts = {}

        # Public vote-progress counts (how many eligible votes are in,
        # never who voted for whom) so clients can show "3/5 voted".
        if room.phase is Phase.NIGHT:
            votes_cast = sum(1 for v in room.night_actions
                             if room.living_by_id(v) is not None)
            eligible_voters = len(self._night_actors(room))
        elif room.phase is Phase.VOTING:
            votes_cast = sum(1 for v in room.day_votes
                             if room.living_by_id(v) is not None)
            eligible_voters = len(room.living_players())
        else:
            votes_cast = 0
            eligible_voters = 0

        public = {
            "room_code": room.room_code,
            "phase": room.phase.value,
            "phase_label": room.phase.label,
            "players": public_players,
            "player_count": len(room.players),
            "alive_count": len(room.living_players()),
            "host_id": room.host_id,
            "config": room.config.to_dict(),
            "seconds_remaining": room.seconds_remaining(),
            "last_elimination": room.last_elimination,
            "elimination_history": [dict(e) for e in room.elimination_history],
            "votes_cast": votes_cast,
            "eligible_voter_count": eligible_voters,
            "winner": room.winner,
            "runoff_active": room.runoff_active,
            "runoff_candidate_ids": list(room.runoff_candidates) if room.runoff_active else [],
            # Role display texts in THIS viewer's language (server-owned).
            "role_definitions": localized_definitions(viewer.lang),
            "role_counts": dealt_counts,
        }
        return {"public": public, "private": private}
