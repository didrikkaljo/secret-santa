"""The moves that run a duel from the phones, so that nobody has to sit out as host.

The defender picks the duel on their phone, the duelists answer on theirs, and the others vote
on the 50/50 rounds and the stage duels. Any player can move a duel on to its next round or count
the votes cast so far, so one phone in a pocket cannot hold up the game.

Pure, like the rest of the rules.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from game import duel, rounds, rules
from game.errors import require

State = dict[str, Any]


def pick_duel(state: State, player_id: str, category: str, banks: dict[str, Any], rng: random.Random, now: float) -> State:
    """The pick starts the duel at once, with its first round when it has rounds.

    The defender picks, unless the stealer played Utmanarens val. A persona's cant_pick is their handicap.
    """
    steal = duel.running_steal(state)
    picker = rules.player_in(state, player_id)
    picks_this_time = steal.get("picker", steal["owner"])
    require(
        player_id == picks_this_time,
        "Det är försvararen som väljer duell." if picks_this_time == steal["owner"] else "Utmanaren väljer duell den här gången.",
    )
    require(not duel.duel_has_started(steal), "Duellen har redan börjat.")
    require(duel.takeover_has_ended(steal, now), "Vänta tills animationen är klar.")
    too_easy_for_them = category in (picker.get("persona") or {}).get("cant_pick", [])
    require(not too_easy_for_them, "Den duellen är för lätt för dig. Välj en annan, du kan ju allt ändå.")
    chosen = duel.choose_category(state, category, banks, rng)
    started = duel.begin_duel(chosen, banks, now)
    is_played_in_rounds = started["steal"]["duel"]["kind"] in duel.ROUND_KINDS
    return rounds.open_round(started, banks, rng, now) if is_played_in_rounds else started


def next_round(state: State, player_id: str, banks: dict[str, Any], rng: random.Random, now: float) -> State:
    rules.player_in(state, player_id)
    steal = duel.running_steal(state)
    require(not duel.duel_is_finished(steal), "Duellen är slut.")
    return rounds.open_round(state, banks, rng, now)


def answer(state: State, player_id: str, value: Any, now: float, *, passing: bool = False) -> State:
    rules.player_in(state, player_id)
    return rounds.submit_answer(state, player_id, value, now, passing=passing)


def vote(state: State, voter_id: str, chosen_id: str) -> State:
    """A vote in a 50/50 round, or for the better performance in a stage duel."""
    rules.player_in(state, voter_id)
    steal = duel.running_steal(state)
    if steal["duel"]["kind"] == duel.STAGE:
        return _vote_on_stage(state, voter_id, chosen_id)
    return rounds.vote_on_round(state, voter_id, chosen_id)


def count_votes(state: State, player_id: str) -> State:
    rules.player_in(state, player_id)
    steal = duel.running_steal(state)
    if steal["duel"]["kind"] == duel.STAGE:
        return _count_stage_votes(state)
    return rounds.count_round_votes(state)


# --- the stage duel: one vote, and a level vote goes to the defender -------------


def _running_stage_duel(state: State) -> dict[str, Any]:
    steal = duel.running_steal(state)
    require(steal["duel"]["kind"] == duel.STAGE, "Det här är ingen scenduell.")
    require(duel.duel_is_running(steal), "Duellen pågår inte.")
    return steal


def _vote_on_stage(state: State, voter_id: str, chosen_id: str) -> State:
    steal = _running_stage_duel(state)
    votes = steal["duel"]["votes"]
    require(voter_id in rounds.voters(state, steal), "Snyggt försök, men duellanterna röstar inte på sig själva.")
    require(voter_id not in votes, "Du har redan röstat. En röst per person, även i den här familjen.")
    require(duel.is_duelist(steal, chosen_id), "Rösta på en av duellanterna.")
    new = copy.deepcopy(state)
    new["steal"]["duel"]["votes"][voter_id] = chosen_id
    everyone_has_voted = set(rounds.voters(new, new["steal"])) <= set(new["steal"]["duel"]["votes"])
    if everyone_has_voted:
        _decide_stage(new["steal"])
    return new


def _count_stage_votes(state: State) -> State:
    steal = _running_stage_duel(state)
    require(bool(steal["duel"]["votes"]), "Ingen har röstat än.")
    new = copy.deepcopy(state)
    _decide_stage(new["steal"])
    return new


def _decide_stage(steal: dict[str, Any]) -> None:
    votes = steal["duel"]["votes"]
    winner = duel.winner_or_owner_on_draw(
        steal,
        stealer_points=sum(1 for chosen in votes.values() if chosen == steal["stealer"]),
        owner_points=sum(1 for chosen in votes.values() if chosen == steal["owner"]),
    )
    duel.finish(steal, winner)
