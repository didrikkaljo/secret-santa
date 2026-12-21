import pytest

from game import host_actions, rules, settings
from game.errors import RuleError
from tests.helpers import (
    TurnsInArrivalOrder,
    all_unwrapped,
    assert_line_is_consistent,
    begin,
    lobby,
    start_steal,
    started,
    unwrap,
)


# --- fix a player -----------------------------------------------------------


def test_rename_refuses_a_name_another_player_has_but_allows_your_own():
    state, (ada, _, _) = lobby(3)
    with pytest.raises(RuleError, match="Någon annan"):
        host_actions.rename(state, ada, "bo")
    assert host_actions.rename(state, ada, "ADA")["players"][ada]["name"] == "ADA"


def test_a_player_added_by_hand_needs_no_selfie_and_joins_the_line():
    state, _ = started(2)
    state, added = host_actions.add_player_by_hand(state, "Grandma")
    assert state["players"][added]["selfie"] is None
    assert state["players"][added]["number"] == 3


def test_removing_a_player_who_holds_a_gift_is_rejected():
    state, (ada, _, _) = all_unwrapped(3)
    with pytest.raises(RuleError, match="Flytta deras paket"):
        host_actions.remove_player(state, ada)


def test_removing_a_player_who_is_in_a_duel_is_rejected():
    state, (ada, _, cy) = started(3)
    state = start_steal(unwrap(state, ada), cy, 1)
    with pytest.raises(RuleError, match="mitt i en duell"):
        host_actions.remove_player(state, cy)


def test_removing_the_player_whose_turn_it_is_passes_the_turn():
    state, (ada, bo, cy) = started(3)
    state = unwrap(state, ada)
    state = host_actions.remove_player(state, bo)
    assert bo not in state["players"]
    assert rules.is_players_turn(state, cy)


def test_a_player_removed_in_the_lobby_leaves_no_gap_in_the_numbers():
    state, (ada, bo, cy) = lobby(3)
    state = rules.start(host_actions.remove_player(state, bo), TurnsInArrivalOrder())
    assert [state["players"][p]["number"] for p in (ada, cy)] == [1, 2]
    state, late = rules.join(state, "Late", "selfie.jpg")
    assert state["players"][late]["number"] == 3


def test_the_host_can_give_back_and_take_away_a_steal_attempt():
    state, (ada, _, _) = lobby(3)
    state = host_actions.take_away_steal_attempt(state, ada)
    assert state["players"][ada]["steal_attempts_left"] == settings.DEFAULTS["steal_attempts"] - 1
    assert host_actions.give_back_steal_attempt(state, ada)["players"][ada]["steal_attempts_left"] == 2


# --- fix a gift -------------------------------------------------------------


def test_moving_a_gift_to_a_player_without_one_puts_the_giver_in_their_place_in_line():
    state, (ada, bo, cy) = started(3)
    state = unwrap(state, ada)
    state = host_actions.move_gift(state, 1, cy)
    assert state["gifts"]["1"]["holder"] == cy
    assert state["line"] == [bo, ada] and state["players"][ada]["gift"] is None
    assert rules.is_players_turn(state, bo)
    assert_line_is_consistent(state)


def test_moving_a_gift_to_a_player_who_holds_one_swaps_the_two():
    state, (ada, bo, _) = all_unwrapped(3)
    state = host_actions.move_gift(state, 1, bo)
    assert state["gifts"]["1"]["holder"] == bo and state["gifts"]["2"]["holder"] == ada
    assert_line_is_consistent(state)


def test_moving_the_last_holder_s_gift_reopens_the_turn_for_them():
    state, (ada, bo) = all_unwrapped(2)
    state, late = rules.join(state, "Late", "selfie.jpg")
    state = host_actions.move_gift(state, 1, late)
    assert rules.is_players_turn(state, ada)
    assert_line_is_consistent(state)


def test_deleting_a_gift_puts_its_holder_back_up_and_the_new_gift_reuses_the_number():
    state, (ada, bo, _) = started(3)
    state = unwrap(unwrap(state, ada), bo)
    state = host_actions.delete_gift(state, 1)
    assert "1" not in state["gifts"]
    assert rules.is_players_turn(state, ada)
    state = unwrap(state, ada)
    assert state["gifts"]["1"]["holder"] == ada
    assert rules.who_is_up(state) not in (ada, bo)
    assert_line_is_consistent(state)


def test_deleting_a_gift_that_was_swapped_keeps_every_number_naming_one_gift():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = host_actions.move_gift(state, 1, bo)  # Ada now holds gift 2, Bo holds gift 1
    state = host_actions.delete_gift(state, 2)
    assert rules.is_players_turn(state, ada)
    assert state["line"] == [ada]
    assert_line_is_consistent(state)
    assert unwrap(state, ada)["gifts"]["2"]["holder"] == ada


def test_a_gift_photo_can_be_replaced():
    state, _ = all_unwrapped(2)
    assert host_actions.replace_gift_photo(state, 1, "better.jpg")["gifts"]["1"]["photo"] == "better.jpg"


# --- run the game -----------------------------------------------------------


def test_a_skipped_player_goes_last_in_line():
    state, (ada, bo, cy) = started(3)
    state = host_actions.skip_turn(state)
    assert rules.is_players_turn(state, bo)
    state = unwrap(unwrap(state, bo), cy)
    assert rules.is_players_turn(state, ada)
    with pytest.raises(RuleError, match="fortfarande ett paket"):
        rules.last_call(state)


def test_the_host_can_move_any_waiting_player_to_the_front_of_the_line():
    state, (ada, _, cy) = started(3)
    state = unwrap(state, ada)
    assert rules.is_players_turn(host_actions.set_turn(state, cy), cy)
    assert host_actions.set_turn(state, cy)["line"] == [cy, state["line"][0]]
    with pytest.raises(RuleError, match="väntar inte"):
        host_actions.set_turn(state, ada)


# --- fix a steal ------------------------------------------------------------


def test_cancelling_a_duel_moves_nothing_and_refunds_the_attempt():
    state, (ada, bo, _) = all_unwrapped(3)
    state = host_actions.cancel_duel(begin(start_steal(state, bo, 1)))
    assert state["steal"] is None
    assert state["players"][bo]["steal_attempts_left"] == settings.DEFAULTS["steal_attempts"]
    assert state["gifts"]["1"]["holder"] == ada


def test_the_host_can_decide_a_duel_by_hand_for_a_duelist_only():
    state, (_, bo, cy) = all_unwrapped(3)
    state = start_steal(state, bo, 1)
    with pytest.raises(RuleError, match="duellanter"):
        host_actions.declare_duel_winner(state, cy)
    state = rules.resolve_steal(host_actions.declare_duel_winner(state, bo))
    assert state["gifts"]["1"]["holder"] == bo


def test_a_gift_cannot_be_moved_or_deleted_while_a_steal_runs():
    state, (_, bo, cy) = all_unwrapped(3)
    state = start_steal(state, bo, 1)
    with pytest.raises(RuleError, match="stölden som pågår"):
        host_actions.move_gift(state, 3, bo)
    with pytest.raises(RuleError, match="stölden som pågår"):
        host_actions.delete_gift(state, 3)
