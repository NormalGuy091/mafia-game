"""Game phases and the legal transition order."""

from enum import Enum


class Phase(str, Enum):
    LOBBY = "lobby"
    ROLE_REVEAL = "role_reveal"
    NIGHT = "night"
    DAY = "day"
    VOTING = "voting"
    GAME_OVER = "game_over"

    @property
    def label(self) -> str:
        return {
            Phase.LOBBY: "Lobby",
            Phase.ROLE_REVEAL: "Role reveal",
            Phase.NIGHT: "Night",
            Phase.DAY: "Day discussion",
            Phase.VOTING: "Voting",
            Phase.GAME_OVER: "Game over",
        }[self]

    @property
    def is_timed(self) -> bool:
        return self in (Phase.ROLE_REVEAL, Phase.NIGHT, Phase.DAY, Phase.VOTING)


# Normal flow (victory resolution happens on entering GAME_OVER).
NEXT_PHASE = {
    Phase.ROLE_REVEAL: Phase.NIGHT,
    Phase.NIGHT: Phase.DAY,
    Phase.DAY: Phase.VOTING,
    Phase.VOTING: Phase.NIGHT,
}
