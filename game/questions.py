"""What a round asks, per category. The host reads it out and judges the answers in the room.

Every question is {"question", "unit", "answer"}. A 50/50 statement has no answer:
the two players compare themselves and the host sees who it is.
"""

from __future__ import annotations

import random
from typing import Any

from game import duel, personas, tasks
from game.errors import require

State = dict[str, Any]
Question = dict[str, Any]

REACTION_WAIT_MS = (1500, 5000)


def draw_question(state: State, category: str, banks: tasks.Banks, rng: random.Random) -> Question:
    """Changes the state in place: the drawn question is not asked again until its bank has run out."""
    draw_for = {
        duel.MATHS: _maths_question,
        duel.TRIVIA: _trivia_question,
        duel.NINTENDO: _nintendo_question,
        duel.MAKEUP_AND_SERIES: _makeup_and_series_question,
        duel.ABOUT_US: _about_us_question,
        duel.FIFTY_FIFTY: _fifty_fifty_statement,
        duel.GUESSTIMATE: _guesstimate_question,
        duel.REACTION: _reaction_round,
        duel.ROCK_PAPER_SCISSORS: _rock_paper_scissors_round,
    }[category]
    return draw_for(state, banks, rng)


def _maths_question(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    """Head sums, not homework: one easy step, so speed decides and not who is good at maths."""
    kind = rng.choice(["plus", "minus", "times"])
    if kind == "plus":
        a, b = rng.randint(5, 40), rng.randint(5, 40)
        return {"question": f"{a} + {b}", "unit": None, "answer": str(a + b)}
    if kind == "minus":
        a, b = rng.randint(20, 60), rng.randint(3, 19)
        return {"question": f"{a} − {b}", "unit": None, "answer": str(a - b)}
    a, b = rng.randint(2, 9), rng.randint(2, 10)
    return {"question": f"{a} × {b}", "unit": None, "answer": str(a * b)}


def _trivia_question(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    return _multiple_choice(state, "used_trivia_ids", banks["trivia"], rng)


def _nintendo_question(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    return _multiple_choice(state, "used_nintendo_ids", banks["nintendo"], rng)


def _makeup_and_series_question(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    return _multiple_choice(state, "used_makeup_and_series_ids", banks["makeup_and_series"], rng)


def _multiple_choice(state: State, used_key: str, bank: list[dict[str, Any]], rng: random.Random) -> Question:
    """The answer among three wrong ones, in the same order on both phones."""
    drawn = _draw_unused(state, used_key, bank, rng)
    options = [drawn["answer"], *drawn["wrong"]]
    rng.shuffle(options)
    return {"question": drawn["question"], "unit": None, "answer": drawn["answer"], "options": options}


def _about_us_question(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    """Who of us...? The answer is a player in the game, among up to three others. Preferably not a duelist,
    who would know the answer about themselves."""
    playing_as = {player["persona"]["id"]: player for player in state["players"].values() if player.get("persona")}
    is_about_nobody = lambda question: question["answer"] == personas.NOBODY  # noqa: E731
    askable = [q for q in banks.get("about_us", []) if q["answer"] in playing_as or is_about_nobody(q)]
    require(bool(askable), "Det finns inga familjefrågor om dem som är med. Välj en annan duell.")
    duelists = {state["steal"]["stealer"], state["steal"]["owner"]} if state.get("steal") else set()
    not_about_a_duelist = [q for q in askable if is_about_nobody(q) or playing_as[q["answer"]]["id"] not in duelists]
    drawn = _draw_unused(state, "used_about_us_ids", not_about_a_duelist or askable, rng)

    right = personas.NOBODY_OPTION if is_about_nobody(drawn) else playing_as[drawn["answer"]]["name"]
    everyone_else = [player["name"] for player in state["players"].values() if player["name"] != right]
    names = [*([] if is_about_nobody(drawn) else [right]), *rng.sample(everyone_else, min(3, len(everyone_else)))]
    rng.shuffle(names)
    return {"question": drawn["question"], "unit": None, "answer": right, "options": [*names, personas.NOBODY_OPTION]}


def _reaction_round(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    """Both phones wait the same random time before they turn green."""
    wait_ms = rng.randint(REACTION_WAIT_MS[0], REACTION_WAIT_MS[1])
    return {"question": "Tryck så fort skärmen blir grön", "unit": "ms", "answer": None, "wait_ms": wait_ms}


def _rock_paper_scissors_round(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    return {"question": "Sten, sax eller påse?", "unit": None, "answer": None}


def _fifty_fifty_statement(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    """Every trait comes with its opposite and one of the two is drawn, so neither player is favoured."""
    trait = _draw_unused(state, "used_trait_ids", banks["fifty_fifty"], rng)
    statement = rng.choice([trait["wins"], trait["opposite"]])
    return {"question": statement, "unit": None, "answer": None}


def _guesstimate_question(state: State, banks: tasks.Banks, rng: random.Random) -> Question:
    drawn = _draw_unused(state, "used_guesstimate_ids", banks["guesstimates"], rng)
    return {"question": drawn["question"], "unit": drawn["unit"], "answer": drawn["answer"]}


def _draw_unused(state: State, used_key: str, bank: list[dict[str, Any]], rng: random.Random) -> dict[str, Any]:
    used = state.setdefault(used_key, [])
    drawn = rng.choice(tasks.not_yet_used(bank, used, key=lambda item: item["id"]))
    tasks.remember_used(used, drawn["id"], len(bank))
    return drawn
