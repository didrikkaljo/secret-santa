"""The secret banks and the drawing of stage tasks.

The banks (tasks, animals, trivia) are only ever handed to the rules and to
the host page. Nothing here is sent to players.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

State = dict[str, Any]
Banks = dict[str, Any]

BANKS_FOLDER = Path(__file__).parent / "banks"


def load_banks(folder: Path = BANKS_FOLDER) -> Banks:
    stage = json.loads((folder / "tasks.json").read_text(encoding="utf-8"))
    trivia = json.loads((folder / "trivia.json").read_text(encoding="utf-8"))
    fifty_fifty = json.loads((folder / "fifty_fifty.json").read_text(encoding="utf-8"))
    guesstimates = json.loads((folder / "guesstimates.json").read_text(encoding="utf-8"))
    nintendo = json.loads((folder / "nintendo.json").read_text(encoding="utf-8"))
    makeup_and_series = json.loads((folder / "smink_serier.json").read_text(encoding="utf-8"))
    return {
        "tasks": stage["tasks"],
        "animals": stage["animals"],
        "trivia": trivia,
        "fifty_fifty": fifty_fifty,
        "guesstimates": guesstimates,
        "nintendo": nintendo,
        "makeup_and_series": makeup_and_series,
    }


def not_yet_used(bank: list[Any], used: list[Any], key=lambda item: item) -> list[Any]:
    """What is left of a bank this cycle; the whole bank again once all of it has been used."""
    left = [item for item in bank if key(item) not in used]
    return left or list(bank)


def remember_used(used: list[Any], item: Any, bank_size: int) -> None:
    """Changes `used` in place. Starts a new cycle when the whole bank has been used."""
    whole_bank_has_been_used = len(used) >= bank_size
    if whole_bank_has_been_used:
        used.clear()
    if item not in used:
        used.append(item)


def draw_task(
    state: State, banks: Banks, rng: random.Random, *, other_than: str | None = None
) -> dict[str, Any]:
    """Both players get this one task. For the animal task that includes one shared animal."""
    fresh = not_yet_used(banks["tasks"], state["used_task_ids"], key=lambda task: task["id"])
    fresh_and_different = [task for task in fresh if task["id"] != other_than]
    any_different = [task for task in banks["tasks"] if task["id"] != other_than]
    drawn = rng.choice(fresh_and_different or any_different or fresh)

    animal = None
    if drawn.get("needs_animal"):
        animal = rng.choice(not_yet_used(banks["animals"], state["used_animals"]))
    text = drawn["text"].replace("{animal}", animal) if animal else drawn["text"]
    return {"id": drawn["id"], "title": drawn["title"], "text": text, "animal": animal}


def mark_task_used(state: State, task: dict[str, Any], banks: Banks) -> None:
    """Changes the state in place. Called when the duel starts, so a re-rolled task is not spent."""
    remember_used(state["used_task_ids"], task["id"], len(banks["tasks"]))
    if task["animal"]:
        remember_used(state["used_animals"], task["animal"], len(banks["animals"]))
