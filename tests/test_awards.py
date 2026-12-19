"""Stilpoäng and the awards, counted from the settled steals."""

from __future__ import annotations

import random

from game import awards, duel, phone_duel, public_view, rounds, rules
from tests.helpers import BANKS, all_unwrapped, begin, decide_steal, start_steal

AFTER_THE_TAKEOVER = 100.0


def steal(state, stealer, gift):
    return rules.start_steal(state, stealer, gift, random.Random(1), now=0.0)


def test_a_won_steal_and_a_defence_are_worth_two_points_each():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = decide_steal(steal(state, bo, 1), bo)
    state = decide_steal(steal(state, cy, 1), bo)
    assert awards.style(state)["points"] == {ada: 0, bo: 4, cy: 0}


def test_winning_back_your_own_gift_is_revenge():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = decide_steal(steal(state, bo, 1), bo)  # Bo takes Ada's gift
    state = decide_steal(steal(state, ada, 1), ada)  # and Ada takes it back
    assert state["last_steal"]["revenge"]
    assert awards.style(state)["points"][ada] == awards.POINTS["stolen"] + awards.POINTS["revenge"]
    assert any(award["title"] == "Hämnaren" and award["players"] == [ada] for award in awards.awards(state))


def test_three_duels_won_in_a_row_is_a_hattrick():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = decide_steal(steal(state, bo, 1), ada)  # Ada defends
    state = decide_steal(steal(state, cy, 1), ada)  # and defends again
    state = decide_steal(steal(state, ada, 2), ada)  # then steals
    assert awards.style(state)["in_a_row"][ada] == 3
    assert awards.style(state)["points"][ada] == 2 + 2 + 2 + awards.POINTS["hattrick"]


def test_a_lost_duel_ends_a_run():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = decide_steal(steal(state, bo, 1), ada)
    state = decide_steal(steal(state, cy, 1), cy)
    assert ada not in awards.style(state)["in_a_row"]


def test_stage_votes_count_for_the_one_they_were_for():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = phone_duel.pick_duel(steal(state, bo, 1), ada, duel.STAGE, BANKS, random.Random(1), AFTER_THE_TAKEOVER)
    state = rules.resolve_steal(phone_duel.vote(state, cy, bo))
    assert awards.style(state)["points"][bo] == awards.POINTS["stolen"] + awards.POINTS["stage_vote"]


def test_a_quick_reaction_earns_a_point_and_the_fastest_gets_an_award():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = phone_duel.pick_duel(steal(state, bo, 1), ada, duel.REACTION, BANKS, random.Random(1), AFTER_THE_TAKEOVER)
    for bo_ms, ada_ms in ((180, 300), (190, 320)):
        state = phone_duel.answer(state, bo, bo_ms, now=1.0)
        state = phone_duel.answer(state, ada, ada_ms, now=2.0)
        if state["steal"]["duel"]["status"] != "finished":
            state = phone_duel.next_round(state, bo, BANKS, random.Random(2), now=3.0)
    state = rules.resolve_steal(state)
    assert awards.style(state)["points"][bo] == awards.POINTS["stolen"] + awards.POINTS["quick"]
    fastest = next(award for award in awards.awards(state) if award["title"] == "Snabbast i stan")
    assert fastest["players"] == [bo] and "180 ms" in fastest["why"]


def test_the_awards_reach_the_screens_only_when_the_game_has_ended():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = decide_steal(steal(state, bo, 1), bo)
    assert public_view.public_view(state)["awards"] is None
    for player_id in (ada, bo, cy):
        if rules.has_steal_attempt_left(state["players"][player_id]):
            state = rules.stop_stealing(state, player_id)
    assert state["phase"] == rules.ENDED
    titles = {award["title"]: award["players"] for award in public_view.public_view(state)["awards"]}
    assert titles["Kvällens tjuv"] == [bo] and titles["Största offret"] == [ada]
    assert sorted(titles["Pacifisten"]) == sorted([ada, cy])


def test_a_right_answer_from_the_room_is_worth_a_stilpoang_and_the_most_make_the_couch_expert():
    state, (ada, bo, cy, di) = all_unwrapped(4)
    state = rounds.open_round(begin(start_steal(state, bo, 1, kind=duel.MATHS)), BANKS, random.Random(1))
    for seed in (2, 3):
        right = state["steal"]["duel"]["round"]["answer"]
        state = rounds.submit_answer(state, cy, right, now=1.0)
        state = rounds.submit_answer(rounds.submit_answer(state, bo, right, now=2.0), ada, "fel", now=3.0)
        if not duel.duel_is_finished(state["steal"]):
            state = rounds.open_round(state, BANKS, random.Random(seed))
    state = rules.resolve_steal(state)
    assert state["log"][-1]["room_right"] == {cy: 2}
    assert awards.style(state)["points"][cy] == 2 * awards.POINTS["room_right"]
    assert any(award["title"] == "Soffexperten" and award["players"] == [cy] for award in awards.awards(state))
