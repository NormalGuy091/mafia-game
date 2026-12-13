"""Player records."""

import secrets
import uuid
from dataclasses import dataclass, field
from typing import Optional

from .roles import Role

MAX_NAME_LENGTH = 24


class PlayerError(ValueError):
    pass


def validate_name(name) -> str:
    if not isinstance(name, str):
        raise PlayerError("player name must be text")
    name = name.strip()
    if not name:
        raise PlayerError("player name must not be empty")
    if len(name) > MAX_NAME_LENGTH:
        raise PlayerError(f"player name must be at most {MAX_NAME_LENGTH} characters")
    if any(ord(ch) < 32 for ch in name):
        raise PlayerError("player name contains control characters")
    if name.startswith("/"):
        raise PlayerError("player name must not start with '/' (used for CLI commands)")
    return name


def new_session_token() -> str:
    return secrets.token_hex(16)


@dataclass
class Player:
    name: str
    player_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    session_token: str = field(default_factory=new_session_token)
    role: Optional[Role] = None
    alive: bool = True
    connected: bool = True
    is_host: bool = False
    join_seq: int = 0
    lang: str = "en"  # preferred language for server-sent role texts

    def to_public_dict(self, reveal_role: bool = False) -> dict:
        data = {
            "player_id": self.player_id,
            "name": self.name,
            "alive": self.alive,
            "connected": self.connected,
            "is_host": self.is_host,
            # Roles are public only once revealed (death or game over).
            "role": self.role.value if (reveal_role and self.role) else None,
        }
        return data

    def reset_for_new_game(self) -> None:
        self.role = None
        self.alive = True
