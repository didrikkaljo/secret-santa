"""The players, set up before the evening: who they are, and questions only the family can answer.

`personas.json` sits next to server.py and is never committed: it is about real people, and the fork is public.
`personas.example.json` shows the shape. Without the file, players join with any name, as before.

    {
      "personas": [
        {"id": "anna", "name": "Anna", "job": "Barnmorska",
         "good_at": ["Huvudräkning"], "bad_at": ["Att sjunga rent"],
         "tagline": "Har aldrig förlorat i Alfapet", "lines": ["Jag har räknat på det här. Du förlorar."],
         "cant_pick": ["maths"]}
      ],
      "about_us": [
        {"id": "japan", "question": "Vem av oss har bott i Japan?", "answer": "anna"}
      ],
      "fifty_fifty": [...], "tasks": [...]   (optional: added to the ordinary banks)
    }

`lines` is what the persona says in the speech bubble when they duel, in their own voice; without any, the big
screen shows `facts` instead.
`cant_pick` is the handicap: duels this player may not choose, because they would win them too easily.
An answer in `about_us` is a persona id, or "ingen" when the true answer is none of us. "Ingen av oss" is always
one of the options, so a question whose answer is nobody is not given away. A question about someone is drawn only
while that persona is in the game.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from game import duel

Persona = dict[str, Any]

PUBLIC_FIELDS = ("id", "name", "job", "good_at", "bad_at", "tagline", "facts", "lines", "cant_pick")
NOBODY = "ingen"  # the answer to a "Vem av oss...?" question that none of us is
NOBODY_OPTION = "Ingen av oss"


class PersonaFileError(ValueError):
    """The personas file has a mistake. The message says where."""


def load(path: Path) -> dict[str, list[dict[str, Any]]]:
    """Nothing set up is the same as an empty file: free names, no family questions."""
    if not path.exists():
        return {"personas": [], "about_us": [], "fifty_fifty": [], "tasks": []}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as broken:
        raise PersonaFileError(f"{path.name} is not valid JSON: {broken}") from broken
    personas = [_checked_persona(entry) for entry in raw.get("personas", [])]
    known_ids = [persona["id"] for persona in personas]
    _require(len(known_ids) == len(set(known_ids)), "Two personas share an id.")
    about_us = [_checked_question(entry, set(known_ids)) for entry in raw.get("about_us", [])]
    question_ids = [question["id"] for question in about_us]
    _require(len(question_ids) == len(set(question_ids)), "Two about_us questions share an id.")
    return {
        "personas": personas,
        "about_us": about_us,
        "fifty_fifty": list(raw.get("fifty_fifty", [])),
        "tasks": list(raw.get("tasks", [])),
    }


def add_to_banks(banks: dict[str, Any], set_up: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """The family's own 50/50 statements and stage tasks join the ordinary ones."""
    return banks | {
        "personas": set_up["personas"],
        "about_us": set_up["about_us"],
        "fifty_fifty": banks["fifty_fifty"] + set_up["fifty_fifty"],
        "tasks": banks["tasks"] + set_up["tasks"],
    }


def public(persona: Persona) -> Persona:
    """What everyone may see of a persona: it is shown on the big screen when they duel."""
    return {field: persona.get(field) for field in PUBLIC_FIELDS}


def persona_in(banks: dict[str, Any], persona_id: str) -> Persona | None:
    return next((persona for persona in banks.get("personas", []) if persona["id"] == persona_id), None)


def _checked_persona(entry: dict[str, Any]) -> Persona:
    _require(isinstance(entry, dict) and entry.get("id") and entry.get("name"), f"A persona needs an id and a name: {entry}")
    cant_pick = list(entry.get("cant_pick", []))
    facts = entry.get("facts", [])
    _require(isinstance(facts, list) and all(isinstance(fact, str) for fact in facts), f"{entry['name']}: facts is a list of sentences.")
    lines = entry.get("lines", [])
    _require(isinstance(lines, list) and all(isinstance(line, str) for line in lines), f"{entry['name']}: lines is a list of sentences.")
    unknown_duels = [category for category in cant_pick if category not in duel.CATEGORIES]
    _require(not unknown_duels, f"{entry['name']}: unknown duel in cant_pick: {unknown_duels}. Use {list(duel.CATEGORIES)}.")
    return {
        "id": str(entry["id"]),
        "name": str(entry["name"]),
        "job": entry.get("job"),
        "good_at": list(entry.get("good_at", [])),
        "bad_at": list(entry.get("bad_at", [])),
        "tagline": entry.get("tagline"),
        "facts": [fact.strip() for fact in facts if fact.strip()],
        "lines": [line.strip() for line in lines if line.strip()],
        "cant_pick": cant_pick,
    }


def _checked_question(entry: dict[str, Any], known_ids: set[str]) -> dict[str, Any]:
    _require(isinstance(entry, dict) and entry.get("id") and entry.get("question"), f"A question needs an id and a question: {entry}")
    answer_is_known = entry.get("answer") in known_ids or entry.get("answer") == NOBODY
    _require(answer_is_known, f"The answer to '{entry.get('question')}' is not a persona id or \"{NOBODY}\": {entry.get('answer')}")
    return {"id": str(entry["id"]), "question": str(entry["question"]), "answer": str(entry["answer"])}


def _require(condition: Any, message: str) -> None:
    if not condition:
        raise PersonaFileError(message)
