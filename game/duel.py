"""What every duel shares: the category the defender picks, the start and the winner rule.

Nothing here is decided on a phone. The defender says the category out loud and the host enters it.

Pure. A duel lives inside state["steal"]["duel"].
"""

from __future__ import annotations

import copy
import random
from typing import Any

from game import tasks
from game.errors import require

State = dict[str, Any]
Steal = dict[str, Any]

# How a duel is played.
QUIZ, STAGE, FIFTY_FIFTY, GUESSTIMATE = "quiz", "stage", "fifty_fifty", "guesstimate"
REACTION, ROCK_PAPER_SCISSORS = "reaction", "rps"
ROUND_KINDS = (QUIZ, FIFTY_FIFTY, GUESSTIMATE, REACTION, ROCK_PAPER_SCISSORS)  # best of three
ANSWERED_ON_THE_PHONES = (QUIZ, GUESSTIMATE, REACTION, ROCK_PAPER_SCISSORS)
VOTED_ON_BY_THE_ROOM = (FIFTY_FIFTY, STAGE)  # a stage duel is one vote

# What the defender picks from. Maths and trivia are both quiz duels, with one subject for all three rounds.
MATHS, TRIVIA, ABOUT_US = "maths", "trivia", "about_us"  # about_us: questions about the family, from personas.json
NINTENDO, MAKEUP_AND_SERIES = "nintendo", "makeup_and_series"  # each side of the family's home ground
QUIZ_SUBJECTS = (MATHS, TRIVIA, ABOUT_US, NINTENDO, MAKEUP_AND_SERIES)
CATEGORIES = (TRIVIA, NINTENDO, MAKEUP_AND_SERIES, ABOUT_US, MATHS, GUESSTIMATE, REACTION, ROCK_PAPER_SCISSORS, FIFTY_FIFTY, STAGE)

CHOOSING, WAITING_TO_START, RUNNING, FINISHED = "choosing", "waiting_to_start", "running", "finished"


# --- named conditions -------------------------------------------------------


def is_duelist(steal: Steal, player_id: str) -> bool:
    return player_id in (steal["stealer"], steal["owner"])


def takeover_has_ended(steal: Steal, now: float) -> bool:
    return now >= steal["takeover_ends_at"]


def category_is_chosen(steal: Steal) -> bool:
    return steal["duel"]["status"] != CHOOSING


def duel_has_started(steal: Steal) -> bool:
    return steal["duel"]["status"] in (RUNNING, FINISHED)


def duel_is_waiting_to_start(steal: Steal) -> bool:
    return steal["duel"]["status"] == WAITING_TO_START


def duel_is_running(steal: Steal) -> bool:
    return steal["duel"]["status"] == RUNNING


def duel_is_finished(steal: Steal) -> bool:
    return steal["duel"]["status"] == FINISHED


# --- building ---------------------------------------------------------------


def not_yet_chosen() -> dict[str, Any]:
    """Rule 4: a steal starts without a duel. The defender picks its category."""
    return {"kind": None, "status": CHOOSING, "winner": None}


def category_of(a_duel: dict[str, Any]) -> str | None:
    is_a_quiz = a_duel["kind"] == QUIZ
    return a_duel["subject"] if is_a_quiz else a_duel["kind"]


def _fresh_duel(state: State, category: str, banks: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    is_a_quiz = category in QUIZ_SUBJECTS
    fresh: dict[str, Any] = {
        "kind": QUIZ if is_a_quiz else category,
        "status": WAITING_TO_START,
        "winner": None,
    }
    if is_a_quiz:
        fresh["subject"] = category
    if fresh["kind"] in ROUND_KINDS:
        fresh |= {"score": {}, "rounds_played": 0, "rounds_opened": 0, "round": None, "closed_rounds": []}
    else:
        fresh["task"] = tasks.draw_task(state, banks, rng)
        fresh["votes"] = {}
    return fresh


def running_steal(state: State) -> Steal:
    require(state["steal"] is not None, "Ingen stöld pågår.")
    return state["steal"]


# --- moves ------------------------------------------------------------------


def choose_category(state: State, category: str, banks: dict[str, Any], rng: random.Random) -> State:
    """The host enters what the defender picked. It can be changed until the duel starts."""
    steal = running_steal(state)
    require(not duel_has_started(steal), "Duellen har redan börjat.")
    require(category in CATEGORIES, "Välj en av duellerna på listan.")
    new = copy.deepcopy(state)
    new["steal"]["duel"] = _fresh_duel(new, category, banks, rng)
    return new


def begin_duel(state: State, banks: dict[str, Any], now: float) -> State:
    """The host starts it. From here on the kind and the task are public."""
    steal = running_steal(state)
    require(category_is_chosen(steal), "Välj först den duell försvararen valde.")
    require(duel_is_waiting_to_start(steal), "Duellen har redan börjat.")
    require(takeover_has_ended(steal, now), "Vänta tills animationen är klar.")
    new = copy.deepcopy(state)
    started = new["steal"]["duel"]
    started["status"] = RUNNING
    if started["kind"] == STAGE:
        tasks.mark_task_used(new, started["task"], banks)
    return new


def reroll_task(state: State, banks: dict[str, Any], rng: random.Random) -> State:
    steal = running_steal(state)
    require(duel_is_waiting_to_start(steal), "Duellen har redan börjat.")
    require(steal["duel"]["kind"] == STAGE, "Bara en scenduell har en uppgift.")
    new = copy.deepcopy(state)
    current = new["steal"]["duel"]["task"]
    new["steal"]["duel"]["task"] = tasks.draw_task(new, banks, rng, other_than=current["id"])
    return new


# --- helpers that change a steal in place (only ever called on a copy) ------


def winner_or_owner_on_draw(steal: Steal, *, stealer_points: int, owner_points: int) -> str:
    """Rule 4: a drawn duel goes to the owner."""
    stealer_is_ahead = stealer_points > owner_points
    return steal["stealer"] if stealer_is_ahead else steal["owner"]


def finish(steal: Steal, winner_id: str) -> None:
    steal["duel"]["status"] = FINISHED
    steal["duel"]["winner"] = winner_id
