"""Room state: who is seated, the current phase, votes and timers."""

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from config import GameConfig
from .phases import Phase
from .player import Player, PlayerError, validate_name
from .roles import Role, team_of


class RoomError(ValueError):
    pass


@dataclass
class Room:
    room_code: str
    host_id: str
    config: GameConfig = field(default_factory=GameConfig)
    players: Dict[str, Player] = field(default_factory=dict)
    phase: Phase = Phase.LOBBY
    deadline: Optional[float] = None        # monotonic seconds
    night_votes: Dict[str, str] = field(default_factory=dict)
    # voter_id -> {"action": "kill"|"protect"|"reveal", "target_id": str}
    night_actions: Dict[str, dict] = field(default_factory=dict)
    # seer_id -> {"player_id": str, "team": str} (persists across days)
    investigation_results: Dict[str, dict] = field(default_factory=dict)
    day_votes: Dict[str, str] = field(default_factory=dict)
    runoff_active: bool = False
    runoff_candidates: List[str] = field(default_factory=list)
    winner: Optional[str] = None            # "mafia" | "civilian"
    last_elimination: Optional[dict] = None
    elimination_history: List[dict] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    _seq: int = 0

    # -- membership ------------------------------------------------------
    def add_player(self, name: str) -> Player:
        name = validate_name(name)
        if len(self.players) >= self.config.max_players:
            raise RoomError("room is full")
        if any(p.name.casefold() == name.casefold() for p in self.players.values()):
            raise RoomError("that name is already taken in this room")
        self._seq += 1
        player = Player(name=name, join_seq=self._seq,
                        is_host=(len(self.players) == 0))
        self.players[player.player_id] = player
        if self.host_id == "" :
            self.host_id = player.player_id
        return player

    def remove_player(self, player_id: str) -> Player:
        player = self.players.pop(player_id, None)
        if player is None:
            raise RoomError("player not in room")
        self.ensure_host()
        return player

    def ensure_host(self) -> None:
        """Transfer hosting to the earliest connected player if needed."""
        host = self.players.get(self.host_id)
        if host is not None and host.connected:
            return
        for player in self.ordered_players():
            if player.connected:
                self._set_host(player)
                return
        # Nobody connected: keep a seated host so the room stays valid.
        if host is None and self.players:
            self._set_host(self.ordered_players()[0])

    def _set_host(self, player: Player) -> None:
        for p in self.players.values():
            p.is_host = False
        player.is_host = True
        self.host_id = player.player_id

    # -- queries ---------------------------------------------------------
    def get(self, player_id: str) -> Player:
        player = self.players.get(player_id)
        if player is None:
            raise RoomError("player not in room")
        return player

    def ordered_players(self) -> List[Player]:
        return sorted(self.players.values(), key=lambda p: p.join_seq)

    def living_players(self) -> List[Player]:
        return [p for p in self.ordered_players() if p.alive]

    def living_by_team(self, team: str) -> List[Player]:
        return [p for p in self.living_players() if team_of(p.role) == team]

    def living_mafia(self) -> List[Player]:
        return self.living_by_team("mafia")

    def living_civilians(self) -> List[Player]:
        return self.living_by_team("town")

    def living_by_id(self, player_id: str) -> Optional[Player]:
        p = self.players.get(player_id)
        return p if (p is not None and p.alive) else None

    # -- phase helpers ---------------------------------------------------
    def set_phase(self, phase: Phase, duration: Optional[int] = None) -> None:
        self.phase = phase
        if phase.is_timed and duration is not None:
            self.deadline = time.monotonic() + duration
        else:
            self.deadline = None

    def seconds_remaining(self) -> Optional[int]:
        if self.deadline is None:
            return None
        remaining = self.deadline - time.monotonic()
        return max(0, int(remaining + 0.999)) if remaining > 0 else 0

    def phase_expired(self) -> bool:
        return (self.deadline is not None
                and time.monotonic() >= self.deadline)

    def clear_votes(self) -> None:
        self.night_votes.clear()
        self.night_actions.clear()
        self.day_votes.clear()
        self.runoff_active = False
        self.runoff_candidates = []

    def reset_match(self) -> None:
        for p in self.players.values():
            p.reset_for_new_game()
        self.clear_votes()
        self.investigation_results.clear()
        self.winner = None
        self.last_elimination = None
        self.elimination_history = []
        self.set_phase(Phase.LOBBY)
