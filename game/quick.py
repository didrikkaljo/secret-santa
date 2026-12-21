"""Snabbfrågor: between duels, the big screen asks everyone one question, for stilpoäng.

A quick question is due when DUELS_BETWEEN steals have been settled since the last one, and nothing else is going on.
The referee's clock opens it and closes it: everyone has the game's quick_answer_seconds (`game/settings.py`), and
it closes early when all have answered.
A right answer gives a stilpoäng, and the first right answer one more. No gift moves.

While it is open no steal can start, so the question has the screens to itself. Unwrapping goes on as usual.
The answer, and what each player answered, stay hidden until it is closed.

Pure, like the rest of the rules.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from game import duel, questions, settings
from game.errors import RuleError, require

State = dict[str, Any]

DUELS_BETWEEN = 2
RESULT_SHOWN_SECONDS = 9.0  # how long the pages show who was right; nothing waits for it

IN_PLAY = ("picking", "last_call")  # the phases of game.rules, which imports this module


# --- named conditions -------------------------------------------------------


def is_open(state: State) -> bool:
    asked = state.get("quick")
    return asked is not None and asked["is_open"]


def time_is_up(state: State, now: float) -> bool:
    return is_open(state) and now >= state["quick"]["answer_by"]


def steals_settled(state: State) -> int:
    return len(state.get("log", []))


def is_due(state: State) -> bool:
    """Not during a steal, and not twice after the same duel."""
    game_is_in_play = state["phase"] in IN_PLAY
    nothing_else_is_going_on = state["steal"] is None and not is_open(state)
    settled_at_the_last_one = (state.get("quick") or {}).get("after_steals", 0)
    enough_duels_since_the_last_one = steals_settled(state) - settled_at_the_last_one >= DUELS_BETWEEN
    return game_is_in_play and nothing_else_is_going_on and enough_duels_since_the_last_one


def everyone_has_answered(state: State) -> bool:
    return set(state["players"]) <= set(state["quick"]["answers"])


def is_right(asked: dict[str, Any], given: dict[str, Any]) -> bool:
    return given["value"] == asked["answer"]


# --- the moves ----------------------------------------------------------------


def open_question(state: State, banks: dict[str, Any], rng: random.Random, now: float) -> State:
    require(is_due(state), "Det är inte dags för en snabbfråga.")
    new = copy.deepcopy(state)
    subject, drawn = _drawn_question(new, banks, rng)
    new["quick"] = {
        "id": (state.get("quick") or {}).get("id", 0) + 1,
        "subject": subject,
        "question": drawn["question"],
        "options": drawn["options"],
        "answer": drawn["answer"],
        "answers": {},
        "is_open": True,
        "answer_by": now + settings.of(state)["quick_answer_seconds"],
        "after_steals": steals_settled(state),
    }
    return new


def _drawn_question(state: State, banks: dict[str, Any], rng: random.Random) -> tuple[str, dict[str, Any]]:
    """Changes the state in place. Every other question is about the family, when there are any about those playing."""
    asked_before = (state.get("quick") or {}).get("id", 0)
    family_is_next = asked_before % 2 == 1 and bool(banks.get("about_us"))
    if family_is_next:
        try:
            return duel.ABOUT_US, questions.draw_question(state, duel.ABOUT_US, banks, rng)
        except RuleError:
            pass  # nobody the questions are about is playing: trivia it is
    return duel.TRIVIA, questions.draw_question(state, duel.TRIVIA, banks, rng)


def answer(state: State, player_id: str, value: Any, now: float) -> State:
    """One answer each. The question closes the moment the last player answers."""
    require(player_id in state["players"], "Den spelaren är inte med i spelet.")
    require(is_open(state), "Ingen snabbfråga är öppen.")
    require(not time_is_up(state, now), "Tiden är ute.")
    asked = state["quick"]
    require(player_id not in asked["answers"], "Du har redan svarat. Första svaret gäller.")
    require(value in asked["options"], "Välj ett av svaren.")
    new = copy.deepcopy(state)
    new["quick"]["answers"][player_id] = {"value": value, "at": now}
    if everyone_has_answered(new):
        _close(new, now)
    return new


def close_out_of_time(state: State, now: float) -> State:
    """The referee's clock calls this when the time is up."""
    require(time_is_up(state, now), "Tiden är inte ute än.")
    new = copy.deepcopy(state)
    _close(new, now)
    new["quick"]["out_of_time"] = True
    return new


def _close(state: State, now: float) -> None:
    """Changes the state in place (only ever called on a copy). The log is what the stilpoäng are counted from."""
    asked = state["quick"]
    asked["is_open"] = False
    asked["shown_until"] = now + RESULT_SHOWN_SECONDS
    right_in_the_order_they_answered = [player for player, given in asked["answers"].items() if is_right(asked, given)]
    asked["right"] = sorted(right_in_the_order_they_answered)
    asked["first"] = right_in_the_order_they_answered[0] if right_in_the_order_they_answered else None
    state.setdefault("quick_log", []).append({"id": asked["id"], "right": asked["right"], "first": asked["first"]})
