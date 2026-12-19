"""What earlier games have already asked, so a new game does not ask it again.

Within one game the rules never repeat a question until its bank has run out (questions.py, tasks.py). This carries
that memory over to the next game: a rehearsal before the evening must not give away the questions of the evening.

The memory lives in asked-questions.json next to server.py, outside data/, so that ./fresh-start.sh does not move it
away with the old game. Delete the file to forget everything. When a game has used up a whole bank, the memory of that
bank starts over too, so the game never runs dry.

Pure apart from `load`, `save` and `from_saved_games`, which read and write files.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from game import store

Asked = dict[str, list[Any]]

# Where the rules keep each bank's used items in the state, and which bank that is.
USED_KEYS = {
    "used_trivia_ids": "trivia",
    "used_nintendo_ids": "nintendo",
    "used_makeup_and_series_ids": "makeup_and_series",
    "used_guesstimate_ids": "guesstimates",
    "used_trait_ids": "fifty_fifty",
    "used_about_us_ids": "about_us",
    "used_task_ids": "tasks",
    "used_animals": "animals",
}


def _ids_in(banks: dict[str, Any], used_key: str) -> set[Any]:
    bank = banks.get(USED_KEYS[used_key], [])
    return {item["id"] if isinstance(item, dict) else item for item in bank}


def remember(asked: Asked, state: dict[str, Any], banks: dict[str, Any]) -> Asked:
    """Adds what this game has asked. A bank asked in full starts over from what this game has asked."""
    remembered: Asked = {}
    for used_key in USED_KEYS:
        used_now = list(state.get(used_key, []))
        merged = list(dict.fromkeys([*asked.get(used_key, []), *used_now]))
        whole_bank = _ids_in(banks, used_key)
        the_whole_bank_was_asked = bool(whole_bank) and whole_bank <= set(merged)
        remembered[used_key] = used_now if the_whole_bank_was_asked else merged
    return remembered


def seeded(state: dict[str, Any], asked: Asked) -> dict[str, Any]:
    """A new game that already counts what earlier games asked as used."""
    return state | {used_key: list(asked.get(used_key, [])) for used_key in USED_KEYS}


def load(path: Path) -> Asked | None:
    if not path.is_file():
        return None
    return {key: list(value) for key, value in json.loads(path.read_text(encoding="utf-8")).items() if key in USED_KEYS}


def save(path: Path, asked: Asked) -> None:
    store.save_json(path, asked)


def from_saved_games(states_folders: list[Path], banks: dict[str, Any]) -> Asked:
    """What the games saved on this computer asked: the current one and the ones fresh-start.sh moved aside.

    Every recorded change is read, not only the latest: "Nytt spel" on the host page empties the used lists.
    """
    asked: Asked = {}
    for folder in states_folders:
        for change in store.recorded_changes(folder):
            recorded = store.recorded_state(folder, change["id"])
            if recorded:
                asked = remember(asked, recorded, banks)
    return asked
