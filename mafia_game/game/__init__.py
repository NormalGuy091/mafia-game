"""Authoritative game logic. No networking or terminal code lives here."""

from .engine import GameEngine, GameError
from .phases import Phase
from .roles import Role

__all__ = ["GameEngine", "GameError", "Phase", "Role"]
