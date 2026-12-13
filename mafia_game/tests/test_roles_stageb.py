"""Stage B roles: Doctor (protect), Seer (reveal), counts, localized texts."""

import time

import pytest

from game.engine import GameError
from game.phases import Phase
from game.roles import Role, role_counts_for
from tests.conftest import make_started_game


def advance(engine, room):
    room.deadline = time.monotonic() - 1
    assert engine.expire_room(room.room_code) is True


def by_role(players, code):
    return next(p for p in players.values() if p.role is not None and p.role.value == code)


def test_role_counts_by_player_number():
    assert role_counts_for(5) == {"mafia": 1, "doctor": 0, "seer": 0, "civilian": 4}
    counts6 = role_counts_for(6)
    assert counts6["seer"] == 1 and counts6["doctor"] == 0 and counts6["mafia"] == 2
    counts8 = role_counts_for(8)
    assert counts8 == {"mafia": 2, "doctor": 1, "seer": 1, "civilian": 4}
    assert role_counts_for(12)["civilian"] == 7


def test_role_counts_override_validation(engine):
    with pytest.raises(ValueError):
        role_counts_for(5, role_counts_override={"mafia": 1, "civilian": 3})
    with pytest.raises(ValueError):
        role_counts_for(5, role_counts_override={"mafia": 1, "wizard": 4})
    with pytest.raises(ValueError):
        role_counts_for(5, role_counts_override={"mafia": 3, "civilian": 2})


def test_doctor_protect_saves_mafia_target(engine):
    counts = {"mafia": 1, "doctor": 1, "seer": 1, "civilian": 5}
    room, players = make_started_game(
        engine, names=tuple(f"P{i}" for i in range(8)),
        config={"role_counts": counts})
    advance(engine, room)  # -> night
    mafia = by_role(players, "mafia")
    doctor = by_role(players, "doctor")
    seer = by_role(players, "seer")
    victim = next(p for p in players.values()
                  if p.role is Role.CIVILIAN)
    # Doctor acts first: the night must not resolve until the Mafia acts.
    engine.cast_vote(room.room_code, doctor.player_id, victim.player_id)
    assert room.phase is Phase.NIGHT
    engine.cast_vote(room.room_code, seer.player_id, victim.player_id)
    assert room.phase is Phase.NIGHT
    engine.cast_vote(room.room_code, mafia.player_id, victim.player_id)
    assert room.phase is Phase.DAY
    assert victim.alive
    assert room.last_elimination["reason"] == "protected"
    assert room.last_elimination["eliminated"] is False
    assert room.elimination_history == []


def test_doctor_can_protect_self(engine):
    counts = {"mafia": 1, "doctor": 1, "seer": 0, "civilian": 3}
    room, players = make_started_game(
        engine, names=("A", "B", "C", "D", "E"),
        config={"role_counts": counts})
    advance(engine, room)
    mafia = by_role(players, "mafia")
    doctor = by_role(players, "doctor")
    engine.cast_vote(room.room_code, doctor.player_id, doctor.player_id)
    engine.cast_vote(room.room_code, mafia.player_id, doctor.player_id)
    assert room.phase is Phase.DAY
    assert doctor.alive
    assert room.last_elimination["reason"] == "protected"


def test_seer_reveal_is_private_and_persists(engine):
    counts = {"mafia": 1, "doctor": 0, "seer": 1, "civilian": 3}
    room, players = make_started_game(
        engine, names=("A", "B", "C", "D", "E"),
        config={"role_counts": counts})
    advance(engine, room)  # night
    seer = by_role(players, "seer")
    mafia = by_role(players, "mafia")
    civilian = by_role(players, "civilian")
    with pytest.raises(GameError):
        engine.cast_vote(room.room_code, seer.player_id, seer.player_id)
    engine.cast_vote(room.room_code, seer.player_id, mafia.player_id)
    seer_view = engine.state_for(room, seer.player_id)
    result = seer_view["private"]["investigation_result"]
    assert result == {"player_id": mafia.player_id, "team": "mafia"}
    # Nobody else receives the Seer's result.
    assert engine.state_for(room, civilian.player_id)["private"][
        "investigation_result"] is None
    assert engine.state_for(room, mafia.player_id)["private"][
        "investigation_result"] is None
    # Duplicate night action rejected.
    with pytest.raises(GameError):
        engine.cast_vote(room.room_code, seer.player_id, civilian.player_id)
    # Finish the night; the result is still there during the day.
    engine.cast_vote(room.room_code, mafia.player_id, civilian.player_id)
    assert room.phase is Phase.DAY
    assert engine.state_for(room, seer.player_id)["private"][
        "investigation_result"]["team"] == "mafia"


def test_civilian_has_no_night_action(engine):
    room, players = make_started_game(engine)
    advance(engine, room)
    civilian = by_role(players, "civilian")
    with pytest.raises(GameError) as exc:
        engine.cast_vote(room.room_code, civilian.player_id, players["Alice"].player_id)
    assert exc.value.code == "NO_NIGHT_ACTION"


def test_localized_role_definitions_per_player(engine):
    room, host = engine.create_room("HostID", lang="id")
    _, guest = engine.join_room(room.room_code, "GuestEN", lang="en")
    id_defs = engine.state_for(room, host.player_id)["public"]["role_definitions"]
    en_defs = engine.state_for(room, guest.player_id)["public"]["role_definitions"]
    assert id_defs["doctor"]["name"] == "Dokter"
    assert "Dokter" in id_defs["doctor"]["description"]
    assert en_defs["doctor"]["name"] == "Doctor"
    assert "Doctor" in en_defs["doctor"]["description"]
    assert id_defs["seer"]["name"] == "Peramal"
    assert id_defs["civilian"]["name"] == "Warga"
    # Switching language mid-lobby re-localizes that player's next view.
    engine.set_language(room.room_code, host.player_id, "en")
    flipped = engine.state_for(room, host.player_id)["public"]["role_definitions"]
    assert flipped["doctor"]["name"] == "Doctor"
    # Unknown languages fall back to English.
    engine.set_language(room.room_code, host.player_id, "xx")
    assert engine.state_for(
        room, host.player_id)["public"]["role_definitions"]["doctor"]["name"] == "Doctor"


def test_role_counts_in_state(engine):
    room, players = make_started_game(
        engine, names=tuple(f"P{i}" for i in range(8)))
    view = engine.state_for(room, next(iter(players.values())).player_id)
    assert view["public"]["role_counts"] == {
        "mafia": 2, "doctor": 1, "seer": 1, "civilian": 4}
    assert set(view["public"]["role_definitions"]) == {
        "mafia", "civilian", "doctor", "seer"}


def test_team_victory_with_extra_roles(engine):
    counts = {"mafia": 1, "doctor": 1, "seer": 1, "civilian": 5}
    room, players = make_started_game(
        engine, names=tuple(f"P{i}" for i in range(8)),
        config={"role_counts": counts})
    mafia = by_role(players, "mafia")
    town = [p for p in players.values() if p.player_id != mafia.player_id]
    assert engine.check_victory(room) is None
    for p in town[1:]:
        p.alive = False
    assert engine.check_victory(room) == "mafia"  # 1 mafia vs 1 town


def test_wire_language_and_set_language(server):
    from tests.test_networking import RawClient

    host = RawClient(server.port)
    host.send("create_room", {"name": "HostID", "lang": "id"})
    resp = host.pump_until(lambda m: m["type"] == "room_created")
    code = resp["payload"]["room_code"]
    guest = RawClient(server.port)
    guest.send("join_room", {"room_code": code, "name": "GuestEN", "lang": "en"})
    guest.pump_until(lambda m: m["type"] == "room_joined")
    host_defs = host.wait_state()["public"]["role_definitions"]
    guest_defs = guest.wait_state()["public"]["role_definitions"]
    assert host_defs["doctor"]["name"] == "Dokter"
    assert guest_defs["doctor"]["name"] == "Doctor"
    host.send("set_language", {"lang": "en"})
    host_state = host.wait_state(
        lambda s: s["public"]["role_definitions"]["doctor"]["name"] == "Doctor")
    description = host_state["public"]["role_definitions"]["doctor"]["description"]
    assert description.startswith("You are the Doctor")
    host.close(); guest.close()
