import random

import pytest

from game import duel, rounds
from game.errors import RuleError
from tests.helpers import BANKS, all_unwrapped, begin, start_steal

ROUND_CATEGORIES = (duel.MATHS, duel.TRIVIA, duel.FIFTY_FIFTY, duel.GUESSTIMATE)


def asked(category=duel.MATHS, seed=1):
    """Ada defends gift 1 against Bo, and the first question is open."""
    state, ids = all_unwrapped(4)
    running = begin(start_steal(state, ids[1], 1, kind=category))
    return rounds.open_round(running, BANKS, random.Random(seed)), ids


def next_question(state, seed=2):
    return rounds.open_round(state, BANKS, random.Random(seed))


@pytest.mark.parametrize("category", ROUND_CATEGORIES)
def test_every_round_category_asks_a_question_the_host_can_judge(category):
    state, _ = asked(category)
    current = state["steal"]["duel"]["round"]
    assert current["number"] == 1 and current["is_open"] and current["question"]
    has_an_answer_to_show = category != duel.FIFTY_FIFTY
    assert (current["answer"] is not None) == has_an_answer_to_show
    assert (current["unit"] is not None) == (category == duel.GUESSTIMATE)


def test_two_rounds_win_the_duel_and_no_third_question_is_asked():
    state, (_, bo, _, _) = asked()
    state = rounds.award_round(next_question(rounds.award_round(state, bo)), bo)
    assert state["steal"]["duel"]["winner"] == bo and duel.duel_is_finished(state["steal"])
    with pytest.raises(RuleError, match="pågår inte"):
        next_question(state)


def test_one_round_each_goes_to_a_third_and_a_round_nobody_took_counts_as_played():
    state, (ada, bo, _, _) = asked()
    state = next_question(rounds.award_round(state, bo))
    state = next_question(rounds.award_round(state, ada))
    assert state["steal"]["duel"]["round"]["number"] == 3
    state = rounds.award_round(state, None)
    assert state["steal"]["duel"]["score"] == {bo: 1, ada: 1}
    assert state["steal"]["duel"]["winner"] == ada  # a drawn duel goes to the owner


def test_only_the_host_s_call_closes_a_round_and_only_for_a_duelist():
    state, (_, bo, cy, _) = asked()
    with pytest.raises(RuleError, match="inte slut än"):
        next_question(state)
    with pytest.raises(RuleError, match="duellanter"):
        rounds.award_round(state, cy)
    state = rounds.award_round(state, bo)
    with pytest.raises(RuleError, match="Ingen rond är öppen"):
        rounds.award_round(state, bo)


def test_earlier_rounds_are_kept_with_their_answers():
    state, (ada, bo, _, _) = asked()
    first = state["steal"]["duel"]["round"]["answer"]
    state = next_question(rounds.award_round(state, bo))
    kept = state["steal"]["duel"]["closed_rounds"]
    assert [(r["number"], r["winner"], r["answer"]) for r in kept] == [(1, bo, first)]


def test_a_stage_duel_has_no_rounds():
    state, ids = all_unwrapped(4)
    running = begin(start_steal(state, ids[1], 1, kind=duel.STAGE))
    with pytest.raises(RuleError, match="spelas inte i ronder"):
        next_question(running)


def test_no_question_repeats_until_its_bank_has_run_out():
    for category in (duel.TRIVIA, duel.FIFTY_FIFTY, duel.GUESSTIMATE):
        state, (ada, _, _, _) = asked(category)
        seen = [state["steal"]["duel"]["round"]["question"]]
        for seed in (2, 3):
            state = next_question(rounds.award_round(state, None if seed == 2 else ada), seed)
            seen.append(state["steal"]["duel"]["round"]["question"])
        if category != duel.FIFTY_FIFTY:
            assert len(set(seen)) == 3


def guessed(state, stealers_guess, owners_guess, now=100.0):
    steal = state["steal"]
    guesses = {steal["stealer"]: stealers_guess, steal["owner"]: owners_guess}
    return rounds.award_closest_guess(state, guesses, now)


def test_the_closest_guess_takes_a_guesstimate_round_from_above_or_below():
    state, (ada, bo, _, _) = asked(duel.GUESSTIMATE)
    answer = state["steal"]["duel"]["round"]["answer"]
    judged = guessed(state, answer + 10, answer - 11)["steal"]["duel"]
    assert judged["round"]["winner"] == bo and judged["score"] == {bo: 1}
    assert judged["round"]["guesses"] == {bo: answer + 10, ada: answer - 11}
    assert guessed(state, 0, answer)["steal"]["duel"]["round"]["winner"] == ada


def test_equally_close_guesses_give_the_round_to_the_defender():
    state, (ada, _, _, _) = asked(duel.GUESSTIMATE)
    answer = state["steal"]["duel"]["round"]["answer"]
    for stealers_guess, owners_guess in ((answer - 5, answer + 5), (answer + 5, answer - 5), (answer, answer)):
        judged = guessed(state, stealers_guess, owners_guess)["steal"]["duel"]
        assert judged["round"]["winner"] == ada and judged["score"] == {ada: 1}
        assert judged["round"]["guesses_were_equally_close"]
    assert not guessed(state, answer, answer + 1)["steal"]["duel"]["round"]["guesses_were_equally_close"]


def test_the_count_up_runs_from_the_host_s_submit_and_holds_the_result_back():
    state, _ = asked(duel.GUESSTIMATE)
    steal = guessed(state, 1, 2, now=100.0)["steal"]
    count_up = steal["duel"]["round"]["count_up"]
    assert count_up["starts_at"] == 100.0 < count_up["stops_at"] < count_up["ends_at"]
    assert rounds.count_up_is_running(steal, count_up["stops_at"])
    assert not rounds.count_up_is_running(steal, count_up["ends_at"])
    assert not rounds.count_up_is_running(state["steal"], 100.0)  # a round judged by hand has no count-up


def test_guesses_are_two_numbers_for_the_two_duelists_in_a_guesstimate_round_only():
    state, (ada, bo, cy, _) = asked(duel.GUESSTIMATE)
    for bad in ({bo: 1}, {bo: 1, cy: 2}, {bo: 1, ada: 2, cy: 3}, None):
        with pytest.raises(RuleError, match="en gissning för var"):
            rounds.award_closest_guess(state, bad, 100.0)
    for not_a_guess in ("12", None, True, -1, float("nan")):
        with pytest.raises(RuleError, match="En gissning är ett tal"):
            guessed(state, not_a_guess, 5)
    with pytest.raises(RuleError, match="Ingen rond är öppen"):
        guessed(guessed(state, 1, 2), 1, 2)
    trivia, _ = asked(duel.TRIVIA)
    with pytest.raises(RuleError, match="Bara en gissa siffran"):
        guessed(trivia, 1, 2)
