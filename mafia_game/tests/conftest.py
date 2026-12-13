import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import GameConfig  # noqa: E402
from game.engine import GameEngine  # noqa: E402


@pytest.fixture()
def engine():
    return GameEngine(rng=random.Random(1234))


def make_started_game(engine, names=("Alice", "Bob", "Carol", "Dave", "Eve"),
                      config=None):
    """Create a room, join everyone, start. Returns (room, {name: player})."""
    cfg = {"night_seconds": 30, "day_seconds": 30, "voting_seconds": 30,
           "role_reveal_seconds": 30}
    if config:
        cfg.update(config)
    room, host = engine.create_room(names[0], cfg)
    players = {names[0]: host}
    for name in names[1:]:
        _, player = engine.join_room(room.room_code, name)
        players[name] = player
    engine.start_game(room.room_code, host.player_id)
    return room, players


def role_of(players, name):
    return players[name].role


def find_player(players, role_value):
    for name, player in players.items():
        if player.role and player.role.value == role_value:
            return name, player
    raise AssertionError(f"no player with role {role_value}")


@pytest.fixture()
def started_game(engine):
    return make_started_game(engine)


@pytest.fixture()
def server():
    from networking.server_network import GameServer

    srv = GameServer(host="127.0.0.1", port=0, engine=GameEngine())
    srv.start_background()
    yield srv
    srv.stop()
