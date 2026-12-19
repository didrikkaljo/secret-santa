import json
import random

from game import duel, gift_names, host_actions, public_view, rounds, rules
from tests.helpers import BANKS, all_unwrapped, begin, start_steal


def everything_a_player_can_see(state, player_id):
    return json.dumps(public_view.player_view(state, player_id))


def test_before_the_duel_starts_players_see_no_kind_task_or_animal():
    state, ids = all_unwrapped(4)
    for seed in range(30):
        waiting = start_steal(state, ids[1], 1, kind=duel.STAGE, seed=seed)
        task = waiting["steal"]["duel"]["task"]
        seen = everything_a_player_can_see(waiting, ids[2])
        assert public_view.public_view(waiting)["steal"]["duel"] is None
        for secret in (task["title"], task["text"], task["id"], duel.QUIZ, duel.MATHS, duel.TRIVIA, "stage"):
            assert secret not in seen
        if task["animal"]:
            assert task["animal"] not in seen


def test_players_do_see_the_takeover_before_the_start():
    state, ids = all_unwrapped(4)
    shown = public_view.public_view(start_steal(state, ids[1], 1))["steal"]
    assert shown["stealer"] == ids[1] and shown["owner"] == ids[0] and shown["gift"] == 1
    assert shown["animation"] and shown["category_chosen"]


def test_a_re_roll_changes_what_the_host_sees_and_nothing_players_see():
    state, ids = all_unwrapped(4)
    waiting = start_steal(state, ids[1], 1, kind=duel.STAGE)
    rerolled = duel.reroll_task(waiting, BANKS, random.Random(9))
    switched = duel.choose_category(waiting, duel.TRIVIA, BANKS, random.Random(9))
    assert public_view.host_view(rerolled) != public_view.host_view(waiting)
    assert public_view.public_view(rerolled) == public_view.public_view(waiting)
    assert public_view.public_view(switched) == public_view.public_view(waiting)


def test_the_task_is_shown_once_the_duel_starts():
    state, ids = all_unwrapped(4)
    running = begin(start_steal(state, ids[1], 1, kind=duel.STAGE))
    shown = public_view.public_view(running)["steal"]["duel"]
    assert shown["kind"] == duel.STAGE
    assert shown["task"] == running["steal"]["duel"]["task"]


def test_a_phone_is_told_which_player_it_is_and_nothing_more():
    state, (_, bo, cy, _) = all_unwrapped(4)
    running = begin(start_steal(state, bo, 1, kind=duel.STAGE))
    assert public_view.player_view(running, cy)["you"] == {"id": cy, "power": None, "struck_out": [], "bet": None}


def test_the_answer_is_hidden_until_the_host_has_said_who_took_the_round():
    state, (_, bo, _, _) = all_unwrapped(4)
    for category in (duel.MATHS, duel.TRIVIA, duel.GUESSTIMATE):
        running = begin(start_steal(state, bo, 1, kind=category))
        assert public_view.public_view(running)["steal"]["duel"]["round"] is None  # no question yet

        running = rounds.open_round(running, BANKS, random.Random(4))
        answer = running["steal"]["duel"]["round"]["answer"]
        asked = public_view.public_view(running)["steal"]["duel"]["round"]
        assert asked["question"] and asked["answer"] is None
        assert public_view.host_view(running)["steal"]["duel"]["round"]["answer"] == answer

        judged = rounds.award_round(running, bo)
        assert public_view.public_view(judged)["steal"]["duel"]["round"]["answer"] == answer


def test_the_view_lists_players_in_line_order_and_never_the_draw_history():
    state, ids = all_unwrapped(3)
    view = public_view.public_view(state)
    assert [player["id"] for player in view["players"]] == ids
    assert [gift["number"] for gift in view["gifts"]] == [1, 2, 3]
    assert not {"used_task_ids", "used_animals", "used_trivia_ids"} & set(view)


def test_the_view_is_a_copy():
    state, ids = all_unwrapped(3)
    public_view.public_view(state)["players"][0]["name"] = "changed"
    public_view.host_view(state)["players"][ids[0]]["name"] = "changed"
    assert state["players"][ids[0]]["name"] == "Ada"


def test_a_winner_declared_before_the_duel_was_picked_can_still_be_shown():
    state, (_, bo, _, _) = all_unwrapped(4)
    state = rules.start_steal(state, bo, 1, random.Random(1), 0.0)
    state = host_actions.declare_duel_winner(state, bo)
    shown = public_view.public_view(state)["steal"]["duel"]
    assert shown["winner"] == bo and shown["score"] == {} and shown["closed_rounds"] == []


def test_when_both_are_right_the_screens_say_who_was_quicker_and_by_how_much():
    from game import phone_duel

    state, (ada, bo, _, _) = all_unwrapped(4)
    state = rules.start_steal(state, bo, 1, random.Random(1), 0.0)
    state = phone_duel.pick_duel(state, ada, duel.TRIVIA, BANKS, random.Random(1), 100.0)
    right = state["steal"]["duel"]["round"]["answer"]
    state = phone_duel.answer(state, ada, right, now=101.0)
    state = phone_duel.answer(state, bo, right, now=102.3)
    shown = public_view.public_view(state)["steal"]["duel"]["round"]
    assert shown["winner"] == ada and shown["right"] == sorted([ada, bo]) and shown["quicker_by"] == 1.3


def test_every_gift_has_a_nickname_of_its_own_even_in_a_game_saved_before_nicknames():
    state, _ = all_unwrapped(6)
    names = [gift["name"] for gift in public_view.public_view(state)["gifts"]]
    assert len(set(names)) == 6 and all(name in gift_names.NAMES for name in names)
    saved_before = {key: value for key, value in state.items() if key != "gift_names"}
    assert public_view.public_view(saved_before)["gifts"][0]["name"] == gift_names.NAMES[0]
