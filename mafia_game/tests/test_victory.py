"""Victory conditions and elimination bookkeeping."""

from game.roles import Role
from tests.conftest import find_player, make_started_game


def test_civilian_win_when_last_mafia_eliminated(engine, started_game):
    room, players = started_game
    assert engine.check_victory(room) is None
    _, mafia = find_player(players, "mafia")
    assert mafia.role is Role.MAFIA
    mafia.alive = False
    assert engine.check_victory(room) == "civilian"


def test_mafia_win_at_parity(engine, started_game):
    room, players = started_game
    _, mafia = find_player(players, "mafia")
    civs = [p for p in players.values() if p.role is Role.CIVILIAN]
    # Kill down to 1 civilian vs 1 mafia -> parity -> Mafia wins.
    for civ in civs[1:]:
        civ.alive = False
    assert civs[0].alive
    assert engine.check_victory(room) == "mafia"


def test_elimination_reveals_role_in_state(engine, started_game):
    room, players = started_game
    _, mafia = find_player(players, "mafia")
    mafia.alive = False
    view = engine.state_for(room, next(iter(players.values())).player_id)
    by_name = {p["name"]: p for p in view["public"]["players"]}
    assert by_name[mafia.name]["role"] == "mafia"
    assert by_name[mafia.name]["alive"] is False


def test_no_win_with_mixed_survivors(engine):
    room, players = make_started_game(engine, names=tuple(f"P{i}" for i in range(8)))
    assert engine.check_victory(room) is None
