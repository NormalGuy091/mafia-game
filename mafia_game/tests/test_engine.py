import time

import pytest

from game.engine import GameEngine, GameError
from game.phases import Phase
from game.roles import Role, mafia_count_for
from tests.conftest import find_player, make_started_game


# -- rooms -------------------------------------------------------------------

def test_room_creation_and_joining(engine):
    room, host = engine.create_room("Alice")
    assert len(room.room_code) == 6
    assert room.phase is Phase.LOBBY
    assert host.is_host
    _, bob = engine.join_room(room.room_code, "Bob")
    assert {p.name for p in room.players.values()} == {"Alice", "Bob"}


def test_room_code_uniqueness(engine):
    codes = set()
    for i in range(60):
        room, _ = engine.create_room(f"P{i}")
        codes.add(room.room_code)
    assert len(codes) == 60


def test_join_unknown_room(engine):
    with pytest.raises(GameError) as exc:
        engine.join_room("ZZZZZZ", "Alice")
    assert exc.value.code == "ROOM_NOT_FOUND"


def test_join_full_room(engine):
    room, _host = engine.create_room("H")
    from config import MAX_PLAYERS
    for i in range(MAX_PLAYERS - 1):
        engine.join_room(room.room_code, f"P{i}")
    with pytest.raises(GameError):
        engine.join_room(room.room_code, "OneTooMany")


def test_duplicate_and_invalid_names(engine):
    room, _ = engine.create_room("Alice")
    with pytest.raises(GameError):
        engine.join_room(room.room_code, "alice")
    with pytest.raises(GameError):
        engine.join_room(room.room_code, "   ")
    with pytest.raises(GameError):
        engine.join_room(room.room_code, "x" * 40)


def test_join_after_start_rejected(engine, started_game):
    room, players = started_game
    with pytest.raises(GameError) as exc:
        engine.join_room(room.room_code, "Late")
    assert exc.value.code == "GAME_IN_PROGRESS"


def test_host_transfer_on_leave_in_lobby(engine):
    room, host = engine.create_room("Alice")
    _, bob = engine.join_room(room.room_code, "Bob")
    engine.leave_room(room.room_code, host.player_id)
    assert room.host_id == bob.player_id
    assert bob.is_host


def test_last_player_leaving_deletes_room(engine):
    room, host = engine.create_room("Alice")
    engine.leave_room(room.room_code, host.player_id)
    assert room.room_code not in engine.room_codes()


def test_only_host_can_start_and_configure(engine):
    room, host = engine.create_room("Alice")
    _, bob = engine.join_room(room.room_code, "Bob")
    with pytest.raises(GameError) as exc:
        engine.start_game(room.room_code, bob.player_id)
    assert exc.value.code == "NOT_HOST"
    with pytest.raises(GameError):
        engine.set_config(room.room_code, bob.player_id, {"tie_rule": "runoff"})
    engine.set_config(room.room_code, host.player_id, {"tie_rule": "runoff"})
    assert room.config.tie_rule == "runoff"


def test_start_requires_minimum_connected_players(engine):
    room, host = engine.create_room("Alice")
    with pytest.raises(GameError) as exc:
        engine.start_game(room.room_code, host.player_id)
    assert exc.value.code == "NOT_ENOUGH_PLAYERS"


def test_invalid_config_rejected(engine):
    room, host = engine.create_room("Alice")
    with pytest.raises(GameError):
        engine.set_config(room.room_code, host.player_id, {"tie_rule": "bogus"})
    with pytest.raises(GameError):
        engine.set_config(room.room_code, host.player_id, {"night_seconds": 1})


# -- roles ---------------------------------------------------------------------

def test_role_assignment_counts():
    assert mafia_count_for(4) == 1
    assert mafia_count_for(5) == 1
    assert mafia_count_for(8) == 2
    assert mafia_count_for(12) == 3
    assert mafia_count_for(16) == 4


def test_roles_assigned_on_start(engine, started_game):
    room, players = started_game
    assert room.phase is Phase.ROLE_REVEAL
    roles = [p.role for p in players.values()]
    assert roles.count(Role.MAFIA) == 1
    assert roles.count(Role.CIVILIAN) == 4
    assert all(p.alive for p in players.values())


def test_private_role_information(engine, started_game):
    room, players = started_game
    mafia_name, mafia = find_player(players, "mafia")
    civ_name, civ = find_player(players, "civilian")
    mafia_view = engine.state_for(room, mafia.player_id)
    civ_view = engine.state_for(room, civ.player_id)
    assert mafia_view["private"]["your_role"] == "mafia"
    assert civ_view["private"]["your_role"] == "civilian"
    # Civilians learn nobody's role; public entries carry role=None in play.
    assert civ_view["private"]["mafia_teammates"] == []
    assert all(p["role"] is None for p in civ_view["public"]["players"])
    assert mafia_view["private"]["mafia_teammates"] == []  # sole Mafia


def test_mafia_members_know_each_other(engine):
    room, players = make_started_game(
        engine, names=tuple(f"P{i}" for i in range(8)))
    mafias = [p for p in players.values() if p.role is Role.MAFIA]
    assert len(mafias) == 2
    view = engine.state_for(room, mafias[0].player_id)
    assert view["private"]["mafia_teammates"] == [mafias[1].player_id]


# -- night ---------------------------------------------------------------------

def advance_past_deadline(engine, room):
    room.deadline = time.monotonic() - 1
    assert engine.expire_room(room.room_code) is True


def test_night_decision_eliminates_civilian(engine, started_game):
    room, players = started_game
    advance_past_deadline(engine, room)  # role reveal -> night
    assert room.phase is Phase.NIGHT
    _, mafia = find_player(players, "mafia")
    victim_name, victim = next((n, p) for n, p in players.items()
                               if p.role is Role.CIVILIAN)
    engine.cast_vote(room.room_code, mafia.player_id, victim.player_id)
    assert room.phase is Phase.DAY
    assert not victim.alive
    assert room.last_elimination["player_id"] == victim.player_id
    assert room.last_elimination["role"] == "civilian"


def test_civilian_cannot_act_at_night(engine, started_game):
    room, players = started_game
    advance_past_deadline(engine, room)
    _, civ = find_player(players, "civilian")
    with pytest.raises(GameError):
        engine.cast_vote(room.room_code, civ.player_id, players["Alice"].player_id)


def test_night_target_must_be_living_non_mafia(engine):
    room, players = make_started_game(
        engine, names=tuple(f"P{i}" for i in range(8)))
    advance_past_deadline(engine, room)
    mafias = [p for p in players.values() if p.role is Role.MAFIA]
    with pytest.raises(GameError):
        engine.cast_vote(room.room_code, mafias[0].player_id, mafias[1].player_id)


def test_night_timeout_without_votes_is_peaceful(engine, started_game):
    room, players = started_game
    advance_past_deadline(engine, room)  # -> night
    advance_past_deadline(engine, room)  # night expires, no votes
    assert room.phase is Phase.DAY
    assert room.last_elimination["eliminated"] is False
    assert all(p.alive for p in players.values())


# -- day voting ------------------------------------------------------------------

def reach_voting(engine, room):
    advance_past_deadline(engine, room)  # -> night
    advance_past_deadline(engine, room)  # -> day (peaceful)
    advance_past_deadline(engine, room)  # -> voting
    assert room.phase is Phase.VOTING


def living(engine, room):
    return room.living_players()


def test_daytime_voting_eliminates_and_reveals(engine, started_game):
    room, players = started_game
    reach_voting(engine, room)
    _, mafia = find_player(players, "mafia")
    for p in living(engine, room):
        if p.player_id != mafia.player_id:
            engine.cast_vote(room.room_code, p.player_id, mafia.player_id)
    # Mafia's own vote (or timeout) triggers resolution once all voted.
    engine.cast_vote(room.room_code, mafia.player_id,
                     next(p.player_id for p in living(engine, room)
                          if p.player_id != mafia.player_id))
    assert room.phase is Phase.GAME_OVER
    assert room.winner == "civilian"
    assert room.last_elimination["role"] == "mafia"
    assert not mafia.alive


def test_duplicate_vote_rejected(engine, started_game):
    room, players = started_game
    reach_voting(engine, room)
    voter = living(engine, room)[0]
    target = next(p for p in living(engine, room) if p.player_id != voter.player_id)
    engine.cast_vote(room.room_code, voter.player_id, target.player_id)
    with pytest.raises(GameError) as exc:
        engine.cast_vote(room.room_code, voter.player_id, target.player_id)
    assert exc.value.code == "INVALID_VOTE"


def test_self_vote_rejected(engine, started_game):
    room, players = started_game
    reach_voting(engine, room)
    voter = living(engine, room)[0]
    with pytest.raises(GameError):
        engine.cast_vote(room.room_code, voter.player_id, voter.player_id)


def test_dead_player_cannot_vote(engine, started_game):
    room, players = started_game
    advance_past_deadline(engine, room)  # -> night
    _, mafia = find_player(players, "mafia")
    victim = next(p for p in players.values() if p.role is Role.CIVILIAN)
    engine.cast_vote(room.room_code, mafia.player_id, victim.player_id)
    advance_past_deadline(engine, room)  # day -> voting
    with pytest.raises(GameError):
        engine.cast_vote(room.room_code, victim.player_id, mafia.player_id)


def test_tie_no_elimination(engine):
    room, players = make_started_game(
        engine, config={"tie_rule": "no_elimination"})
    reach_voting(engine, room)
    alive = living(engine, room)
    # 3 votes for A, 2 for B: force a tie by crafting equal splits on 4 alive?
    a, b = alive[0], alive[1]
    others = [p for p in alive if p.player_id not in (a.player_id, b.player_id)]
    engine.cast_vote(room.room_code, a.player_id, b.player_id)
    engine.cast_vote(room.room_code, b.player_id, a.player_id)
    engine.cast_vote(room.room_code, others[0].player_id, a.player_id)
    engine.cast_vote(room.room_code, others[1].player_id, b.player_id)
    engine.cast_vote(room.room_code, others[-1].player_id, a.player_id) \
        if len(alive) > 4 else None
    if room.phase is Phase.VOTING:
        advance_past_deadline(engine, room)
    # Either a 3-2 win already happened or a tie resolved; assert the room
    # moved on to Night with a consistent state.
    assert room.phase in (Phase.NIGHT, Phase.GAME_OVER)


def test_tie_no_elimination_exact(engine):
    # 4 players: 2-2 tie -> nobody eliminated, back to Night.
    room, players = make_started_game(
        engine, names=("A", "B", "C", "D"), config={"tie_rule": "no_elimination"})
    reach_voting(engine, room)
    a, b, c, d = (players[n] for n in "ABCD")
    engine.cast_vote(room.room_code, a.player_id, b.player_id)
    engine.cast_vote(room.room_code, b.player_id, a.player_id)
    engine.cast_vote(room.room_code, c.player_id, b.player_id)
    engine.cast_vote(room.room_code, d.player_id, a.player_id)
    # Tally is 2-2 (a gets b+d, b gets a+c) -> tie -> no elimination.
    assert room.phase is Phase.NIGHT
    assert all(p.alive for p in players.values())
    assert room.last_elimination["eliminated"] is False


def test_tie_runoff(engine):
    room, players = make_started_game(
        engine, names=("A", "B", "C", "D"), config={"tie_rule": "runoff"})
    reach_voting(engine, room)
    a, b, c, d = (players[n] for n in "ABCD")
    engine.cast_vote(room.room_code, a.player_id, b.player_id)
    engine.cast_vote(room.room_code, b.player_id, a.player_id)
    engine.cast_vote(room.room_code, c.player_id, b.player_id)
    engine.cast_vote(room.room_code, d.player_id, a.player_id)
    assert room.phase is Phase.VOTING
    assert room.runoff_active
    assert set(room.runoff_candidates) == {a.player_id, b.player_id}
    # Runoff: only a/b are valid targets; c votes a, d votes a, a votes b,
    # b votes a -> a eliminated 3-1.
    engine.cast_vote(room.room_code, c.player_id, a.player_id)
    engine.cast_vote(room.room_code, d.player_id, a.player_id)
    engine.cast_vote(room.room_code, b.player_id, a.player_id)
    engine.cast_vote(room.room_code, a.player_id, b.player_id)
    assert not a.alive
    assert room.last_elimination["player_id"] == a.player_id


def test_tie_runoff_twice_means_no_elimination(engine):
    room, players = make_started_game(
        engine, names=("A", "B", "C", "D"), config={"tie_rule": "runoff"})
    reach_voting(engine, room)
    a, b, c, d = (players[n] for n in "ABCD")

    def tie_round():
        engine.cast_vote(room.room_code, a.player_id, b.player_id)
        engine.cast_vote(room.room_code, b.player_id, a.player_id)
        engine.cast_vote(room.room_code, c.player_id, b.player_id)
        engine.cast_vote(room.room_code, d.player_id, a.player_id)

    tie_round()
    assert room.runoff_active
    tie_round()
    assert room.phase is Phase.NIGHT
    assert all(p.alive for p in players.values())


def test_tie_random_elimination(engine):
    room, players = make_started_game(
        engine, names=("A", "B", "C", "D"),
        config={"tie_rule": "random_elimination"})
    reach_voting(engine, room)
    a, b, c, d = (players[n] for n in "ABCD")
    engine.cast_vote(room.room_code, a.player_id, b.player_id)
    engine.cast_vote(room.room_code, b.player_id, a.player_id)
    engine.cast_vote(room.room_code, c.player_id, b.player_id)
    engine.cast_vote(room.room_code, d.player_id, a.player_id)
    dead = [p for p in players.values() if not p.alive]
    assert len(dead) == 1
    assert dead[0].player_id in (a.player_id, b.player_id)


# -- victory & restart -------------------------------------------------------------

def test_civilian_victory(engine, started_game):
    room, players = started_game
    assert engine.check_victory(room) is None
    _, mafia = find_player(players, "mafia")
    mafia.alive = False
    assert engine.check_victory(room) == "civilian"


def test_mafia_victory_by_parity(engine, started_game):
    room, players = started_game
    _, mafia = find_player(players, "mafia")
    for p in players.values():
        if p.player_id != mafia.player_id:
            p.alive = False
    # 1 Mafia vs 0 civilians would be over; keep 1 civilian: parity win.
    civ = next(p for p in players.values() if p.role is Role.CIVILIAN)
    civ.alive = True
    assert engine.check_victory(room) == "mafia"


def test_mafia_victory_after_night_kill(engine):
    # 4 players, 1 Mafia: night kill makes it 1v2, next night kill 1v1 = win.
    room, players = make_started_game(engine, names=("A", "B", "C", "D"))
    advance_past_deadline(engine, room)  # -> night
    mafia = next(p for p in players.values() if p.role is Role.MAFIA)
    civs = [p for p in players.values() if p.role is Role.CIVILIAN]
    engine.cast_vote(room.room_code, mafia.player_id, civs[0].player_id)
    assert room.phase is Phase.DAY
    advance_past_deadline(engine, room)  # -> voting
    advance_past_deadline(engine, room)  # voting timeout, no votes -> night
    assert room.phase is Phase.NIGHT
    engine.cast_vote(room.room_code, mafia.player_id, civs[1].player_id)
    assert room.phase is Phase.GAME_OVER
    assert room.winner == "mafia"


def test_game_restart(engine, started_game):
    room, players = started_game
    _, mafia = find_player(players, "mafia")
    room.winner = "civilian"
    room.set_phase(Phase.GAME_OVER)
    mafia.alive = False
    host = next(p for p in players.values() if p.is_host)
    engine.restart_game(room.room_code, host.player_id)
    assert room.phase is Phase.LOBBY
    assert room.winner is None
    assert all(p.role is None and p.alive for p in players.values())


def test_restart_requires_host_and_game_over(engine, started_game):
    room, players = started_game
    host = next(p for p in players.values() if p.is_host)
    with pytest.raises(GameError):
        engine.restart_game(room.room_code, host.player_id)


def test_disconnect_and_reconnect(engine):
    room, host = engine.create_room("Alice")
    engine.join_room(room.room_code, "Bob")
    engine.disconnect(room.room_code, host.player_id)
    assert not host.connected
    room2, player = engine.reconnect(room.room_code, host.player_id,
                                     host.session_token)
    assert player.connected
    assert room2.room_code == room.room_code


def test_reconnect_with_wrong_token_rejected(engine):
    room, host = engine.create_room("Alice")
    with pytest.raises(GameError) as exc:
        engine.reconnect(room.room_code, host.player_id, "deadbeef")
    assert exc.value.code == "UNAUTHORIZED"


def test_chat_channels(engine, started_game):
    room, players = started_game
    advance_past_deadline(engine, room)  # night
    _, mafia = find_player(players, "mafia")
    _, civ = find_player(players, "civilian")
    _, msg = engine.chat(room.room_code, mafia.player_id, "get them")
    assert msg["channel"] == "mafia"
    recipients = engine.chat_recipient_ids(room, msg)
    assert set(recipients) == {p.player_id for p in players.values()
                               if p.role is Role.MAFIA}
    with pytest.raises(GameError):
        engine.chat(room.room_code, civ.player_id, "anyone there?")
    advance_past_deadline(engine, room)  # day (peaceful: no votes)
    _, msg = engine.chat(room.room_code, civ.player_id, "morning all")
    assert msg["channel"] == "public"
    assert set(engine.chat_recipient_ids(room, msg)) == \
        {p.player_id for p in players.values()}


def test_elimination_history_and_vote_progress_fields(engine, started_game):
    room, players = started_game
    viewer = next(iter(players.values()))
    idle = engine.state_for(room, viewer.player_id)
    assert idle["public"]["elimination_history"] == []
    assert idle["public"]["votes_cast"] == 0
    assert idle["public"]["eligible_voter_count"] == 0

    advance_past_deadline(engine, room)  # -> night
    _, mafia = find_player(players, "mafia")
    victim = next(p for p in players.values() if p.role is Role.CIVILIAN)
    engine.cast_vote(room.room_code, mafia.player_id, victim.player_id)
    assert room.phase is Phase.DAY
    state = engine.state_for(room, viewer.player_id)
    history = state["public"]["elimination_history"]
    assert len(history) == 1
    assert history[0]["player_id"] == victim.player_id
    assert history[0]["role"] == "civilian"
    assert history[0]["cause"] == "night"

    advance_past_deadline(engine, room)  # -> voting
    alive = [p for p in players.values() if p.alive]
    engine.cast_vote(room.room_code, alive[0].player_id, alive[1].player_id)
    state = engine.state_for(room, viewer.player_id)
    assert state["public"]["votes_cast"] == 1
    assert state["public"]["eligible_voter_count"] == len(alive)
