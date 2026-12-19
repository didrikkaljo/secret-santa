"""Satsningar: the players who are not in a duel bet on who wins it.

A bet is placed once, on one of the two duelists, from the start of the steal until the first round is over.
Whom each player backed stays hidden until betting closes, so nobody can copy the room. A right bet is a style
point (see awards.py, which counts the bets from the log).

In a 50/50 or a stage duel the room is the judge, so those take no bets: a judge with money on it is no judge.

Pure.
"""

from __future__ import annotations

import copy
from typing import Any

from game import duel
from game.errors import require

State = dict[str, Any]
Steal = dict[str, Any]


# --- named conditions -------------------------------------------------------


def duel_is_judged_by_the_room(steal: Steal) -> bool:
    return steal["duel"].get("kind") in duel.VOTED_ON_BY_THE_ROOM


def the_room_is_judging(steal: Steal) -> bool:
    """Only a started duel's kind is public: before that, the category the host entered is still a secret."""
    return duel.duel_has_started(steal) and duel_is_judged_by_the_room(steal)


def first_round_is_still_undecided(steal: Steal) -> bool:
    played = steal["duel"]
    current = played.get("round")
    return not played.get("closed_rounds") and (current is None or current["is_open"])


def betting_is_open(steal: Steal) -> bool:
    if not duel.duel_has_started(steal):
        return True
    if the_room_is_judging(steal) or duel.duel_is_finished(steal):
        return False
    return first_round_is_still_undecided(steal)


# --- the move ---------------------------------------------------------------


def place_bet(state: State, player_id: str, backed_id: str) -> State:
    steal = duel.running_steal(state)
    require(player_id in state["players"], "Den spelaren finns inte.")
    require(not duel.is_duelist(steal, player_id), "Du får inte satsa på din egen duell. Det kallas insiderhandel.")
    require(duel.is_duelist(steal, backed_id), "Satsa på en av de två i duellen.")
    require(not the_room_is_judging(steal), "Den här duellen röstar ni fram själva. Då blir det inget vadslagande.")
    require(betting_is_open(steal), "För sent. Man satsar innan första ronden är avgjord, inte efter.")
    require(player_id not in steal.get("bets", {}), "Du har redan satsat. Nu får du stå för det.")
    new = copy.deepcopy(state)
    new["steal"].setdefault("bets", {})[player_id] = backed_id
    return new


# --- what the log keeps -----------------------------------------------------


def bets_that_count(steal: Steal) -> dict[str, str]:
    """{bettor: backed duelist}. A duel the room judged pays nothing, whatever was bet before it was picked."""
    if duel_is_judged_by_the_room(steal):
        return {}
    return dict(steal.get("bets", {}))
