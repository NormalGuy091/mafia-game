import random

import pytest

from game.voting import VoteError, break_tie, plurality_outcome, record_vote


def test_record_vote_happy_path():
    votes = {}
    record_vote(votes, "a", "b", ["a", "b"], ["b"])
    assert votes == {"a": "b"}


def test_record_vote_rejects_self():
    with pytest.raises(VoteError):
        record_vote({}, "a", "a", ["a"], ["a"])


def test_record_vote_rejects_duplicate():
    votes = {}
    record_vote(votes, "a", "b", ["a", "b", "c"], ["b", "c"])
    with pytest.raises(VoteError):
        record_vote(votes, "a", "c", ["a", "b", "c"], ["b", "c"])
    # First vote stands.
    assert votes == {"a": "b"}


def test_record_vote_rejects_ineligible_and_invalid_target():
    with pytest.raises(VoteError):
        record_vote({}, "x", "b", ["a"], ["b"])
    with pytest.raises(VoteError):
        record_vote({}, "a", "x", ["a"], ["b"])


def test_plurality_unique_winner():
    outcome = plurality_outcome({"a": "c", "b": "c", "c": "a"})
    assert outcome.winner_id == "c"
    assert outcome.tied_ids == []


def test_plurality_tie():
    outcome = plurality_outcome({"a": "c", "b": "d", "c": "c", "d": "d"})
    assert outcome.winner_id is None
    assert outcome.tied_ids == ["c", "d"]


def test_plurality_no_votes():
    outcome = plurality_outcome({})
    assert outcome.winner_id is None
    assert outcome.tied_ids == []


def test_break_tie_random_picks_a_candidate():
    rng = random.Random(7)
    for _ in range(20):
        winner = break_tie(["a", "b", "c"], "random_elimination", rng)
        assert winner in ("a", "b", "c")


def test_break_tie_other_rules_pick_nobody():
    assert break_tie(["a", "b"], "no_elimination") is None
    assert break_tie(["a", "b"], "runoff") is None
