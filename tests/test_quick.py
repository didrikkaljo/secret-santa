"""Snabbfrågor: one question for everyone between duels, for stilpoäng."""

from __future__ import annotations

import random

import pytest

from game import awards, public_view, quick, rules, settings
from game import live as live_game
from game.errors import RuleError
from tests.helpers import BANKS, TurnsInArrivalOrder, all_unwrapped, decide_steal, started


def steal(state, stealer, gift):
    return rules.start_steal(state, stealer, gift, random.Random(1), now=0.0)


def after_two_duels(player_count=4):
    state, ids = all_unwrapped(player_count)
    state = decide_steal(steal(state, ids[1], 1), ids[0])
    state = decide_steal(steal(state, ids[2], 1), ids[0])
    return state, ids


def asked(player_count=4, now=100.0):
    state, ids = after_two_duels(player_count)
    return quick.open_question(state, BANKS, random.Random(3), now), ids


def a_wrong_answer(state):
    return next(option for option in state["quick"]["options"] if option != state["quick"]["answer"])


def test_no_quick_question_is_due_before_two_duels_are_settled():
    state, (ada, bo, cy, di) = all_unwrapped(4)
    assert not quick.is_due(state)
    state = decide_steal(steal(state, bo, 1), ada)
    assert not quick.is_due(state)
    state = decide_steal(steal(state, cy, 1), ada)
    assert quick.is_due(state)


def test_a_quick_question_waits_for_a_running_steal():
    state, (ada, bo, cy, di) = after_two_duels()
    assert not quick.is_due(steal(state, di, 1))


def test_the_next_quick_question_is_due_two_duels_later():
    state, (ada, bo, cy, di) = asked()
    state = quick.close_out_of_time(state, now=120.0)
    assert not quick.is_due(state)
    state = decide_steal(steal(state, di, 1), ada)
    assert not quick.is_due(state)
    state = decide_steal(steal(state, bo, 1), ada)
    assert quick.is_due(state)


def test_no_quick_question_is_due_when_the_game_has_ended():
    state, (ada, bo) = all_unwrapped(2)
    state = decide_steal(steal(state, bo, 1), ada)
    state = decide_steal(steal(state, ada, 2), bo)
    state = rules.stop_stealing(rules.stop_stealing(state, ada), bo)
    assert state["phase"] == rules.ENDED
    assert not quick.is_due(state)


def test_no_steal_can_start_while_a_quick_question_is_open():
    state, (ada, bo, cy, di) = asked()
    with pytest.raises(RuleError, match="snabbfråga"):
        steal(state, di, 1)
    assert steal(quick.close_out_of_time(state, now=120.0), di, 1)["steal"] is not None


def test_a_gift_can_be_unwrapped_while_a_quick_question_is_open():
    state, (ada, bo, cy) = started(3)
    state = rules.unwrap_gift(state, ada, "gift.jpg")
    state = decide_steal(steal(state, bo, 1), ada)
    state = decide_steal(steal(state, cy, 1), ada)
    state = quick.open_question(state, BANKS, random.Random(3), now=100.0)
    assert rules.unwrap_gift(state, bo, "another.jpg")["players"][bo]["gift"] == 2


def test_the_question_closes_when_everyone_has_answered():
    state, ids = asked()
    for player_id in ids[:-1]:
        state = quick.answer(state, player_id, state["quick"]["answer"], now=105.0)
        assert quick.is_open(state)
    state = quick.answer(state, ids[-1], a_wrong_answer(state), now=106.0)
    assert not quick.is_open(state)
    assert state["quick"]["right"] == sorted(ids[:-1])


def test_a_player_answers_once_and_only_with_one_of_the_options():
    state, (ada, bo, cy, di) = asked()
    with pytest.raises(RuleError, match="Välj ett av svaren"):
        quick.answer(state, ada, "Something else", now=101.0)
    state = quick.answer(state, ada, a_wrong_answer(state), now=101.0)
    with pytest.raises(RuleError, match="redan svarat"):
        quick.answer(state, ada, state["quick"]["answer"], now=102.0)


def test_nobody_answers_after_the_time_is_up():
    state, (ada, bo, cy, di) = asked(now=100.0)
    with pytest.raises(RuleError, match="Tiden är ute"):
        quick.answer(state, ada, state["quick"]["answer"], now=100.0 + settings.DEFAULTS["quick_answer_seconds"])


def test_a_right_answer_is_a_point_and_the_first_right_answer_one_more():
    state, (ada, bo, cy, di) = asked()
    before = awards.style(state)["points"]
    state = quick.answer(state, cy, a_wrong_answer(state), now=101.0)
    state = quick.answer(state, bo, state["quick"]["answer"], now=102.0)
    state = quick.answer(state, ada, state["quick"]["answer"], now=103.0)
    state = quick.close_out_of_time(state, now=100.0 + settings.DEFAULTS["quick_answer_seconds"])
    after = awards.style(state)["points"]
    earned = {player: after[player] - before[player] for player in after}
    assert earned == {ada: 1, bo: 2, cy: 0, di: 0}
    assert state["quick"]["first"] == bo
    assert state["quick"]["out_of_time"]


def test_the_most_quick_questions_right_is_an_award_at_the_end():
    state, (ada, bo, cy, di) = asked()
    state = quick.answer(state, di, state["quick"]["answer"], now=101.0)
    state = quick.close_out_of_time(state, now=120.0)
    assert any(award["title"] == "Snabbtänkt" and award["players"] == [di] for award in awards.awards(state))


def test_the_answer_and_what_each_player_answered_stay_hidden_until_the_question_is_closed():
    state, (ada, bo, cy, di) = asked()
    state = quick.answer(state, ada, state["quick"]["answer"], now=101.0)
    while_open = public_view.player_view(state, bo)["quick"]
    assert while_open["answered"] == [ada]
    assert while_open["answer"] is None and while_open["answers"] is None and while_open["right"] == []

    closed = quick.close_out_of_time(state, now=120.0)
    shown = public_view.public_view(closed)["quick"]
    assert shown["answer"] == state["quick"]["answer"]
    assert shown["answers"] == {ada: state["quick"]["answer"]}
    assert shown["right"] == [ada] and shown["first"] == ada
    assert shown["shown_until"] == 120.0 + quick.RESULT_SHOWN_SECONDS


def test_a_quick_question_is_not_asked_again_in_a_duel():
    state, _ = asked()
    assert len(state["used_trivia_ids"]) == 1


def test_a_game_saved_before_quick_questions_existed_plays_on():
    state, (ada, bo, cy, di) = after_two_duels()
    del state["quick"], state["quick_log"]
    assert public_view.public_view(state)["quick"] is None
    state = quick.open_question(state, BANKS, random.Random(3), now=100.0)
    state = quick.answer(state, ada, state["quick"]["answer"], now=101.0)
    state = quick.close_out_of_time(state, now=120.0)
    assert awards.style(state)["points"][ada] >= 2


# --- the referee's clock ------------------------------------------------------


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def a_live_game_after_two_duels(tmp_path, **settings):
    clock = Clock()
    live = live_game.LiveGame(BANKS, tmp_path, clock=clock, rng=TurnsInArrivalOrder(2), result_pause=0.0, **settings)
    live.state, ids = after_two_duels()
    return live, clock, ids


def test_the_clock_opens_a_quick_question_a_moment_after_the_second_duel(tmp_path):
    live, clock, ids = a_live_game_after_two_duels(tmp_path, quick_pause=6.0)
    live.tick()
    assert not quick.is_open(live.state)
    clock.now += 5.0
    live.tick()
    assert not quick.is_open(live.state)
    clock.now += 1.0
    live.tick()
    assert quick.is_open(live.state)
    assert live.state["quick"]["answer_by"] == clock.now + settings.DEFAULTS["quick_answer_seconds"]


def test_the_clock_closes_a_quick_question_when_its_time_is_up(tmp_path):
    live, clock, (ada, bo, cy, di) = a_live_game_after_two_duels(tmp_path, quick_pause=0.0)
    live.tick()
    live.quick_answer(ada, live.state["quick"]["answer"])
    clock.now += settings.DEFAULTS["quick_answer_seconds"]
    live.tick()
    assert not quick.is_open(live.state)
    assert live.state["quick"]["right"] == [ada]
    live.tick()
    assert not quick.is_open(live.state), "the same duels do not bring a second question"


def test_a_game_with_quick_questions_turned_off_asks_none(tmp_path):
    live, clock, ids = a_live_game_after_two_duels(tmp_path, quick_questions=False)
    clock.now += 60.0
    live.tick()
    live.tick()
    assert live.state["quick"] is None
