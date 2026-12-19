"""Satsningar: the room bets on who wins a duel."""

from __future__ import annotations

import random

import pytest

from game import awards, bets, duel, phone_duel, public_view, rounds, rules
from game.errors import RuleError
from tests.helpers import BANKS, all_unwrapped, decide_steal

AFTER_THE_TAKEOVER = 100.0


def steal(state, stealer, gift):
    return rules.start_steal(state, stealer, gift, random.Random(1), now=0.0)


def picked(state, picker, category):
    return phone_duel.pick_duel(state, picker, category, BANKS, random.Random(1), AFTER_THE_TAKEOVER)


def test_a_right_bet_is_a_style_point_and_a_wrong_one_is_nothing():
    state, (ada, bo, cy, di) = all_unwrapped(4)
    state = steal(state, bo, 1)  # Bo tries to take Ada's gift
    state = bets.place_bet(state, cy, bo)
    state = bets.place_bet(state, di, ada)
    state = decide_steal(state, bo)
    points = awards.style(state)["points"]
    assert points[cy] == awards.POINTS["right_bet"] and points[di] == 0
    assert state["log"][-1]["bets"] == {cy: bo, di: ada}


def test_whom_the_room_backed_stays_hidden_until_the_first_round_is_over():
    state, (ada, bo, cy, di) = all_unwrapped(4)
    state = picked(steal(state, bo, 1), ada, duel.TRIVIA)
    state = bets.place_bet(state, cy, bo)
    shown = public_view.public_view(state)["steal"]
    assert shown["betting_open"] and shown["betted"] == [cy] and shown["bets"] is None
    assert public_view.player_view(state, cy)["you"]["bet"] == bo
    assert public_view.player_view(state, di)["you"]["bet"] is None

    right = state["steal"]["duel"]["round"]["answer"]
    state = rounds.submit_answer(state, bo, right, now=101.0)
    state = rounds.submit_answer(state, ada, right, now=102.0)
    shown = public_view.public_view(state)["steal"]
    assert not shown["betting_open"] and shown["bets"] == {cy: bo}
    with pytest.raises(RuleError, match="För sent"):
        bets.place_bet(state, di, ada)


def test_the_duelists_cannot_bet_and_nobody_bets_twice():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = steal(state, bo, 1)
    with pytest.raises(RuleError, match="egen duell"):
        bets.place_bet(state, ada, ada)
    with pytest.raises(RuleError, match="en av de två"):
        bets.place_bet(state, cy, cy)
    state = bets.place_bet(state, cy, ada)
    with pytest.raises(RuleError, match="redan satsat"):
        bets.place_bet(state, cy, bo)


def test_a_duel_the_room_judges_takes_no_bets_and_pays_none_placed_before_the_pick():
    state, (ada, bo, cy, di) = all_unwrapped(4)
    state = bets.place_bet(steal(state, bo, 1), cy, bo)
    state = picked(state, ada, duel.STAGE)
    assert not public_view.public_view(state)["steal"]["bets_count"]
    with pytest.raises(RuleError, match="röstar ni fram"):
        bets.place_bet(state, di, ada)
    state = decide_steal(state, bo)
    assert awards.style(state)["points"][cy] == 0 and state["log"][-1]["bets"] == {}


def test_the_best_and_the_worst_bettor_get_an_award():
    state, (ada, bo, cy, di) = all_unwrapped(4)
    state = decide_steal(bets.place_bet(bets.place_bet(steal(state, bo, 1), cy, bo), di, ada), bo)
    state = decide_steal(bets.place_bet(bets.place_bet(steal(state, ada, 1), cy, ada), di, bo), ada)  # Ada wins it back
    handed_out = {award["title"]: award["players"] for award in awards.awards(state)}
    assert handed_out["Kvällens orakel"] == [cy]
    assert handed_out["Satsade på fel häst"] == [di]
