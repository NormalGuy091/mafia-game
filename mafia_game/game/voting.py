"""Vote tallying and tie resolution (pure functions, no game state)."""

import random
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional


class VoteError(ValueError):
    pass


def record_vote(votes: Dict[str, str], voter_id: str, target_id: str,
                eligible_voters, valid_targets) -> None:
    """Record one vote, rejecting ineligible/self/duplicate votes."""
    if voter_id not in eligible_voters:
        raise VoteError("you are not allowed to vote right now")
    if voter_id in votes:
        raise VoteError("you have already voted; duplicate votes are not allowed")
    if target_id == voter_id:
        raise VoteError("you cannot vote for yourself")
    if target_id not in valid_targets:
        raise VoteError("that player is not a valid target")
    votes[voter_id] = target_id


def tally_votes(votes: Dict[str, str]) -> Dict[str, int]:
    return dict(Counter(votes.values()))


@dataclass
class VoteOutcome:
    winner_id: Optional[str]      # unique plurality winner, or None
    tied_ids: List[str]           # players tied for first (empty if winner)
    tally: Dict[str, int]


def plurality_outcome(votes: Dict[str, str]) -> VoteOutcome:
    tally = tally_votes(votes)
    if not tally:
        return VoteOutcome(None, [], tally)
    top = max(tally.values())
    leaders = sorted(pid for pid, count in tally.items() if count == top)
    if len(leaders) == 1:
        return VoteOutcome(leaders[0], [], tally)
    return VoteOutcome(None, leaders, tally)


def break_tie(tied_ids: List[str], rule: str,
              rng: Optional[random.Random] = None) -> Optional[str]:
    """Resolve a tie for the rules that pick a single player immediately.

    'runoff' and 'no_elimination' return None here; the engine handles
    runoffs (an extra restricted vote) and plain no-elimination itself.
    """
    if rule == "random_elimination" and tied_ids:
        return (rng or random).choice(list(tied_ids))
    return None
