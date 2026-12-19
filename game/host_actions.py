"""What the host can do to correct the game (rule 8). Pure, like the player moves.

Entering the category, re-rolling a task and judging the rounds are host-only too;
they live with the duels (duel.choose_category, duel.reroll_task, rounds.award_round).
"""

from __future__ import annotations

import copy
from typing import Any

from game import duel, rules
from game.errors import require

State = dict[str, Any]


# --- named guards -----------------------------------------------------------


def player_holds_no_gift(state: State, player_id: str) -> bool:
    return not rules.holds_a_gift(state["players"][player_id])


def player_is_not_in_duel(state: State, player_id: str) -> bool:
    steal = state["steal"]
    return steal is None or not duel.is_duelist(steal, player_id)


# --- fix a player -----------------------------------------------------------


def rename(state: State, player_id: str, name: str) -> State:
    rules.player_in(state, player_id)
    name = rules.clean_name(name)
    require(
        not rules.name_is_taken(state, name, by_other_than=player_id),
        "Någon annan har redan det namnet.",
    )
    new = copy.deepcopy(state)
    new["players"][player_id]["name"] = name
    return new


def replace_selfie(state: State, player_id: str, selfie: str) -> State:
    rules.player_in(state, player_id)
    new = copy.deepcopy(state)
    new["players"][player_id]["selfie"] = selfie
    return new


def add_player_by_hand(state: State, name: str) -> tuple[State, str]:
    """For someone with no phone: no selfie needed. They play through the host."""
    return rules.add_player(state, name, selfie=None)


def remove_player(state: State, player_id: str) -> State:
    """They leave the line too."""
    rules.player_in(state, player_id)
    require(player_holds_no_gift(state, player_id), "Flytta deras paket till någon annan först.")
    require(player_is_not_in_duel(state, player_id), "De är mitt i en duell. Avbryt eller avgör den först.")
    new = copy.deepcopy(state)
    del new["players"][player_id]
    if player_id in new["line"]:
        new["line"].remove(player_id)
    return new


def give_back_steal_attempt(state: State, player_id: str) -> State:
    return _change_steal_attempts(state, player_id, by=+1)


def take_away_steal_attempt(state: State, player_id: str) -> State:
    rules.player_in(state, player_id)
    require(rules.has_steal_attempt_left(state["players"][player_id]), "De har inga stöldförsök kvar.")
    return _change_steal_attempts(state, player_id, by=-1)


def _change_steal_attempts(state: State, player_id: str, *, by: int) -> State:
    rules.player_in(state, player_id)
    new = copy.deepcopy(state)
    new["players"][player_id]["steal_attempts_left"] += by
    return new


# --- fix a gift -------------------------------------------------------------


def move_gift(state: State, gift_number: int, to_player_id: str) -> State:
    """Moves a gift the way a won steal does: a receiver without a gift hands their place in line to the giver."""
    gift = rules.gift_in(state, gift_number)
    rules.player_in(state, to_player_id)
    require(not rules.a_steal_is_running(state), "Avbryt eller avgör stölden som pågår först.")
    require(gift["holder"] != to_player_id, "De har redan det paketet.")
    new = copy.deepcopy(state)
    rules.hand_gift_over(new, gift_number, to_player_id)
    return new


def replace_gift_photo(state: State, gift_number: int, photo: str) -> State:
    rules.gift_in(state, gift_number)
    new = copy.deepcopy(state)
    new["gifts"][str(gift_number)]["photo"] = photo
    return new


def delete_gift(state: State, gift_number: int) -> State:
    """For a gift uploaded by mistake. Its holder is up again, first in line."""
    rules.gift_in(state, gift_number)
    require(not rules.a_steal_is_running(state), "Avbryt eller avgör stölden som pågår först.")
    new = copy.deepcopy(state)
    holder_id = new["gifts"][str(gift_number)]["holder"]
    new["players"][holder_id]["gift"] = None
    del new["gifts"][str(gift_number)]
    new["line"].insert(0, holder_id)
    return new


# --- run the game -----------------------------------------------------------


def skip_turn(state: State) -> State:
    """The skipped player goes last in line."""
    require(rules.who_is_up(state) is not None, "Det är ingens tur.")
    require(not rules.a_steal_is_running(state), "Turerna pausas medan en stöld pågår. Ta en pepparkaka så länge.")
    new = copy.deepcopy(state)
    skipped = new["line"].pop(0)
    new["line"].append(skipped)
    return new


def set_turn(state: State, player_id: str) -> State:
    """Moves a waiting player to the front of the line."""
    require(rules.game_is_in_play(state), "Spelet är inte igång.")
    require(player_id in state["line"], "De väntar inte på att få öppna.")
    new = copy.deepcopy(state)
    new["line"].remove(player_id)
    new["line"].insert(0, player_id)
    return new


# --- fix a steal ------------------------------------------------------------


def cancel_duel(state: State) -> State:
    """Nothing moves and the stealer gets the attempt back."""
    steal = duel.running_steal(state)
    new = copy.deepcopy(state)
    new["players"][steal["stealer"]]["steal_attempts_left"] += 1
    new["steal"] = None
    return new


def declare_duel_winner(state: State, winner_id: str) -> State:
    """Decides the duel by hand, whatever state it is in. rules.resolve_steal then applies it."""
    steal = duel.running_steal(state)
    require(duel.is_duelist(steal, winner_id), "Vinnaren måste vara en av duellanterna.")
    new = copy.deepcopy(state)
    duel.finish(new["steal"], winner_id)
    return new
