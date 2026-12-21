"""The game's settings: set in the lobby, the old values when nobody touches them."""

from __future__ import annotations

import json
import random

import pytest

from game import duel, public_view, quick, rounds, rules, settings
from game.errors import RuleError
from tests.helpers import BANKS, TurnsInArrivalOrder, begin, decide_steal, lobby, start_steal, unwrap
from tests.test_server import Table


def unwrapped_with(player_count, **chosen):
    """A game set up in the lobby, started, with every gift unwrapped."""
    state, ids = lobby(player_count)
    if chosen:
        state = settings.change(state, chosen)
    state = rules.start(state, TurnsInArrivalOrder())
    for player_id in ids:
        state = unwrap(state, player_id)
    return state, ids


def a_round_on_the_phones(state, ids, now=100.0):
    running = begin(start_steal(state, ids[1], 1, kind=duel.MATHS))
    return rounds.open_round(running, BANKS, random.Random(1), now)


# --- a game nobody sets up plays as it always did ----------------------------------


def test_the_defaults_are_the_values_the_game_always_had():
    assert settings.DEFAULTS == {
        "steal_attempts": 2,
        "steals_before_a_gift_locks": 2,
        "duel_answer_seconds": 30,
        "quick_answer_seconds": 20,
    }


def test_a_game_nobody_sets_up_plays_with_the_defaults():
    state, ids = unwrapped_with(4)
    assert "settings" not in state
    assert all(player["steal_attempts_left"] == 2 for player in state["players"].values())
    assert a_round_on_the_phones(state, ids)["steal"]["duel"]["round"]["answer_by"] == 130.0
    twice = decide_steal(start_steal(state, ids[1], 1), ids[1])
    twice = decide_steal(start_steal(twice, ids[2], 1), ids[2])
    assert rules.gift_is_locked(twice, twice["gifts"]["1"])


def test_a_game_saved_before_settings_existed_plays_with_the_defaults():
    state, _ = lobby(2)
    state.pop("settings", None)
    assert settings.of(state) == settings.DEFAULTS


# --- setting it up in the lobby --------------------------------------------------------


def test_every_player_gets_the_chosen_number_of_steals_also_those_who_joined_before():
    state, (ada, _bo) = lobby(2)
    state = settings.change(state, {"steal_attempts": 3})
    state, cy = rules.join(state, "Cy", "selfie-cy.jpg")
    assert [player["steal_attempts_left"] for player in state["players"].values()] == [3, 3, 3]


def test_a_gift_locks_after_the_chosen_number_of_steals():
    state, ids = unwrapped_with(4, steals_before_a_gift_locks=3)
    state = decide_steal(start_steal(state, ids[1], 1), ids[1])
    state = decide_steal(start_steal(state, ids[2], 1), ids[2])
    assert not rules.gift_is_locked(state, state["gifts"]["1"])
    state = decide_steal(start_steal(state, ids[3], 1), ids[3])
    assert rules.gift_is_locked(state, state["gifts"]["1"])
    with pytest.raises(RuleError, match="stulits 3 gånger"):
        start_steal(state, ids[1], 1)


def test_a_duels_round_and_a_quick_question_last_the_chosen_seconds():
    state, ids = unwrapped_with(4, duel_answer_seconds=45, quick_answer_seconds=15)
    assert a_round_on_the_phones(state, ids, now=100.0)["steal"]["duel"]["round"]["answer_by"] == 145.0
    state = decide_steal(start_steal(state, ids[1], 1), ids[0])
    state = decide_steal(start_steal(state, ids[2], 1), ids[0])
    asked = quick.open_question(state, BANKS, random.Random(3), 100.0)
    assert asked["quick"]["answer_by"] == 115.0


def test_settings_change_only_in_the_lobby():
    state, ids = unwrapped_with(2)
    with pytest.raises(RuleError, match="innan spelet har börjat"):
        settings.change(state, {"steal_attempts": 3})


@pytest.mark.parametrize(
    "changes",
    [{"steal_attempts": 0}, {"steal_attempts": 6}, {"steal_attempts": 2.5}, {"steal_attempts": True},
     {"steal_attempts": "3"}, {"duel_answer_seconds": 5}, {"no_such_thing": 3}, {}],
)
def test_a_setting_outside_its_range_or_unknown_is_refused(changes):
    state, _ = lobby(2)
    with pytest.raises(RuleError):
        settings.change(state, changes)


def test_going_back_to_a_default_leaves_nothing_behind():
    state, _ = lobby(2)
    state = settings.change(state, {"steal_attempts": 4, "duel_answer_seconds": 60})
    state = settings.change(state, {"steal_attempts": 2})
    assert state["settings"] == {"duel_answer_seconds": 60}


def test_everyone_sees_the_settings():
    state, ids = lobby(2)
    state = settings.change(state, {"duel_answer_seconds": 60})
    assert public_view.public_view(state)["settings"]["duel_answer_seconds"] == 60
    assert public_view.player_view(state, ids[0])["settings"]["steal_attempts"] == 2


# --- over HTTP, from the big screen ------------------------------------------------------


@pytest.fixture
def table(tmp_path):
    table = Table(tmp_path)
    yield table
    table.close()


def test_the_big_screen_sets_up_the_game_in_the_lobby_and_not_after_the_start(table):
    ada = table.join("Ada")
    table.join("Bo")
    status, _ = table.request("POST", "/api/settings", {"steal_attempts": 3, "quick_answer_seconds": 30})
    assert status == 200
    assert settings.of(table.live.state)["steal_attempts"] == 3
    assert all(player["steal_attempts_left"] == 3 for player in table.live.state["players"].values())
    status, answer = table.request("POST", "/api/settings", {"steal_attempts": 9})
    assert status == 400 and "1 till 5" in answer["error"]

    table.must(ada, "start")
    status, answer = table.request("POST", "/api/settings", {"steal_attempts": 4})
    assert status == 400 and "innan spelet har börjat" in answer["error"]
    assert json.loads(json.dumps(table.live.state["settings"])) == {"steal_attempts": 3, "quick_answer_seconds": 30}
