import random

import pytest

from game import duel, rules, tasks
from game.errors import RuleError
from tests.helpers import BANKS, all_unwrapped, begin, decide_steal, start_steal


def waiting_duel(kind=duel.QUIZ):
    state, ids = all_unwrapped(4)
    return start_steal(state, ids[1], 1, kind=kind), ids


def test_a_duel_does_not_start_before_the_category_is_entered():
    state, (_, bo, _, _) = all_unwrapped(4)
    state = rules.start_steal(state, bo, 1, random.Random(1), 0.0)
    assert not duel.category_is_chosen(state["steal"])
    with pytest.raises(RuleError, match="duell försvararen"):
        duel.begin_duel(state, BANKS, now=state["steal"]["takeover_ends_at"])


def test_a_duel_does_not_start_while_the_takeover_plays():
    state, _ = waiting_duel()
    with pytest.raises(RuleError, match="[Aa]nimationen"):
        duel.begin_duel(state, BANKS, now=state["steal"]["takeover_ends_at"] - 0.1)
    assert duel.duel_is_running(begin(state)["steal"])


def test_the_category_is_one_of_the_five_and_can_be_changed_until_the_duel_starts():
    state, _ = waiting_duel(duel.QUIZ)
    for category in duel.CATEGORIES:
        state = duel.choose_category(state, category, BANKS, random.Random(3))
        assert duel.category_of(state["steal"]["duel"]) == category
        assert duel.duel_is_waiting_to_start(state["steal"])
    with pytest.raises(RuleError, match="Välj en av duellerna"):
        duel.choose_category(state, "karaoke", BANKS, random.Random(1))


def test_nothing_can_be_re_rolled_once_the_duel_has_started():
    state, _ = waiting_duel(duel.STAGE)
    state = begin(state)
    with pytest.raises(RuleError, match="redan börjat"):
        duel.choose_category(state, duel.MATHS, BANKS, random.Random(3))
    with pytest.raises(RuleError, match="redan börjat"):
        duel.reroll_task(state, BANKS, random.Random(3))


def test_a_task_re_roll_always_gives_a_different_task():
    state, _ = waiting_duel(duel.STAGE)
    for seed in range(20):
        before = state["steal"]["duel"]["task"]["id"]
        state = duel.reroll_task(state, BANKS, random.Random(seed))
        assert state["steal"]["duel"]["task"]["id"] != before


def test_a_drawn_duel_goes_to_the_owner():
    state, (ada, bo, _, _) = waiting_duel()
    steal = state["steal"]
    assert duel.winner_or_owner_on_draw(steal, stealer_points=1, owner_points=1) == ada
    assert duel.winner_or_owner_on_draw(steal, stealer_points=0, owner_points=0) == ada
    assert duel.winner_or_owner_on_draw(steal, stealer_points=2, owner_points=1) == bo


def test_no_task_repeats_until_all_four_have_been_used():
    state, ids = all_unwrapped(8)
    seen = []
    for round_number, stealer in enumerate(ids[1:], start=1):
        state = begin(start_steal(state, stealer, 1, kind=duel.STAGE, seed=round_number))
        seen.append(state["steal"]["duel"]["task"]["id"])
        state = decide_steal(state, state["steal"]["owner"])
    assert sorted(seen[:4]) == sorted(task["id"] for task in BANKS["tasks"])
    assert len(seen) == 7  # the bank started over without getting stuck


def test_a_re_rolled_task_is_not_spent():
    state, _ = waiting_duel(duel.STAGE)
    state = duel.reroll_task(state, BANKS, random.Random(5))
    assert state["used_task_ids"] == []


def test_the_animal_task_gives_one_animal_for_both_and_no_animal_repeats_early():
    state, _ = all_unwrapped(2)
    animals = []
    for seed in range(200):
        task = tasks.draw_task(state, BANKS, random.Random(seed), other_than="dance_off")
        if task["id"] != "animal":
            continue
        assert task["animal"] in BANKS["animals"]
        assert task["animal"] in task["text"]
        tasks.mark_task_used(state, task, BANKS)
        state["used_task_ids"].clear()  # keep the animal task drawable; this test is about animals
        animals.append(task["animal"])
        if len(animals) == len(BANKS["animals"]):
            break
    assert sorted(animals) == sorted(BANKS["animals"])
