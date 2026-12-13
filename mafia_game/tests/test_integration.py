"""Full game over real sockets with several independent clients."""

import time

from tests.test_networking import FAST_CONFIG, RawClient, create_and_join


def _players(state):
    return state["public"]["players"]


def _me(state):
    my_id = state["private"]["player_id"]
    return next(p for p in _players(state) if p["player_id"] == my_id)


def play_until_phase(clients, phase, timeout=15.0):
    for _ in range(200):
        for c in clients:
            c.wait_state(lambda s: s["public"]["phase"] == phase, timeout=timeout)
        return
    raise AssertionError(f"never reached phase {phase}")


def test_full_game_over_the_wire(server):
    host, others, code = create_and_join(
        server, ["Host", "P2", "P3", "P4", "P5"])
    clients = [host, *others]
    try:
        host.send("start_game", {})
        play_until_phase(clients, "role_reveal")
        roles = {c.latest_state["private"]["your_role"] for c in clients}
        assert roles == {"mafia", "civilian"}
        mafia_client = next(c for c in clients
                            if c.latest_state["private"]["your_role"] == "mafia")
        civilian_clients = [c for c in clients if c is not mafia_client]

        # --- Night: mafia picks a civilian.
        play_until_phase(clients, "night")
        state = mafia_client.latest_state
        assert state["private"]["can_vote"] is True
        target_id = state["private"]["valid_target_ids"][0]
        mafia_client.send("vote", {"target_id": target_id})
        play_until_phase(clients, "day")
        state = host.latest_state
        assert state["public"]["last_elimination"]["eliminated"] is True
        assert state["public"]["last_elimination"]["role"] == "civilian"
        assert state["public"]["alive_count"] == 4

        # --- Day chat is public to everyone (sender must be alive).
        sender = next(c for c in civilian_clients
                      if _me(c.latest_state)["alive"])
        sender.send("chat", {"text": "sus!"})
        for c in clients:
            c.pump_until(lambda m: m["type"] == "chat_message"
                         and m["payload"].get("text") == "sus!")

        # --- Voting: everyone votes out the mafia -> civilian victory.
        play_until_phase(clients, "voting")

        def mafia_id(state):
            # Roles of the dead are public; find the mafia via a private view
            # is not possible for others, so use the saved from mafia_client.
            return mafia_client.session["player_id"]

        for c in clients:
            if not _me(c.latest_state)["alive"]:
                continue
            c.send("vote", {"target_id": mafia_id(c.latest_state)})
        play_until_phase(clients, "game_over")
        state = host.latest_state
        assert state["public"]["winner"] == "civilian"
        assert all(p["role"] is not None for p in _players(state))

        # --- Host restarts back to the lobby.
        host.send("restart_game", {})
        play_until_phase(clients, "lobby")
        state = host.latest_state
        assert state["public"]["winner"] is None
        assert all(p["alive"] for p in _players(state))
        assert all(p["role"] is None for p in _players(state))
    finally:
        for c in clients:
            c.close()


def test_duplicate_vote_over_the_wire(server):
    host, others, code = create_and_join(server, ["H", "A", "B", "C", "D"])
    clients = [host, *others]
    try:
        host.send("start_game", {})
        play_until_phase(clients, "role_reveal")
        mafia_client = next(
            c for c in clients
            if c.latest_state["private"]["your_role"] == "mafia")
        play_until_phase(clients, "night")
        mafia_client.send(
            "vote",
            {"target_id": mafia_client.latest_state["private"]["valid_target_ids"][0]})
        play_until_phase(clients, "day")
        play_until_phase(clients, "voting", timeout=15.0)
        voter = next(c for c in clients if _me(c.latest_state)["alive"])
        target = next(p["player_id"] for p in _players(voter.latest_state)
                      if p["alive"] and p["player_id"] != _me(voter.latest_state)["player_id"])
        voter.send("vote", {"target_id": target})
        voter.wait_state(lambda s: s["private"]["you_voted"] is True)
        voter.errors.clear()
        voter.send("vote", {"target_id": target})
        err = voter.pump_until(lambda m: m["type"] == "error")
        assert err["payload"]["code"] == "INVALID_VOTE"
    finally:
        for c in clients:
            c.close()
