"""Central configuration for the Mafia game (server, client and tests)."""

from dataclasses import asdict, dataclass
from typing import Optional

DEFAULT_SERVER_HOST = "0.0.0.0"
DEFAULT_CLIENT_HOST = "127.0.0.1"
DEFAULT_PORT = 5000

MIN_PLAYERS = 4
MAX_PLAYERS = 16
MAX_MESSAGE_BYTES = 64 * 1024
ROOM_CODE_LENGTH = 6
# No easily-confused characters (no I, O, 0, 1).
ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

TIE_RULES = ("no_elimination", "runoff", "random_elimination")
MIN_PHASE_SECONDS = 1
MAX_PHASE_SECONDS = 300
# Stricter floor applied to values a host sets from the CLI at runtime.
HOST_MIN_PHASE_SECONDS = 5


@dataclass
class GameConfig:
    """Rules for one room. The server is the only place these are enforced."""

    min_players: int = MIN_PLAYERS
    max_players: int = MAX_PLAYERS
    # None means "auto" (one Mafia per four players, at least one).
    mafia_count: Optional[int] = None
    # Complete {role_code: count} override; None means role_counts_for().
    role_counts: Optional[dict] = None
    tie_rule: str = "no_elimination"
    role_reveal_seconds: int = 8
    night_seconds: int = 30
    day_seconds: int = 45
    voting_seconds: int = 30

    def to_dict(self) -> dict:
        return asdict(self)


def validate_config_updates(updates: dict, player_count: int = 0,
                              min_phase_seconds: int = MIN_PHASE_SECONDS) -> dict:
    """Validate a partial config dict, returning a clean dict of set fields.

    Raises ValueError with a human-readable message on any problem.
    """
    if not isinstance(updates, dict):
        raise ValueError("config must be an object")
    clean = {}
    allowed = set(GameConfig().to_dict())
    for key, value in updates.items():
        if key not in allowed:
            raise ValueError(f"unknown setting: {key}")
        if key == "tie_rule":
            if value not in TIE_RULES:
                raise ValueError(
                    f"tie_rule must be one of: {', '.join(TIE_RULES)}")
            clean[key] = value
        elif key == "mafia_count":
            if value is None or value == "auto":
                clean[key] = None
            elif isinstance(value, int) and not isinstance(value, bool) and value >= 1:
                if player_count >= 2 and value >= player_count - value:
                    raise ValueError(
                        "mafia_count must be smaller than the civilian count")
                clean[key] = value
            else:
                raise ValueError("mafia_count must be a positive integer or 'auto'")
        elif key == "role_counts":
            if value is None:
                clean[key] = None
            elif isinstance(value, dict) and value and all(
                    k in ("mafia", "civilian", "doctor", "seer")
                    and isinstance(v, int) and not isinstance(v, bool) and v >= 0
                    for k, v in value.items()):
                clean[key] = dict(value)
            else:
                raise ValueError(
                    "role_counts must map role codes (mafia/civilian/doctor/seer) "
                    "to non-negative integers")
        elif key in ("min_players", "max_players"):
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"{key} must be an integer")
            clean[key] = value
        else:  # durations
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"{key} must be an integer number of seconds")
            if not (min_phase_seconds <= value <= MAX_PHASE_SECONDS):
                raise ValueError(
                    f"{key} must be between {min_phase_seconds} and "
                    f"{MAX_PHASE_SECONDS} seconds")
            clean[key] = value
    merged = {**GameConfig().to_dict(), **clean} if not player_count else None
    if merged is not None:
        if not (MIN_PLAYERS <= merged["min_players"] <= merged["max_players"] <= 64):
            raise ValueError("min_players/max_players out of range")
    return clean
