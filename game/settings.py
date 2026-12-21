"""The game's settings: how long a duel's round lasts, how many steals everyone gets, and so on.

They are part of the state and can only be changed in the lobby. A game nobody sets up, and a game saved before
settings existed, plays with the defaults, which are the values the game always had.

Pure.
"""

from __future__ import annotations

import copy
from typing import Any

from game.errors import require

State = dict[str, Any]

DEFAULTS = {
    "steal_attempts": 2,  # each player's steals; few players means few steals, so everyone gets two
    "steals_before_a_gift_locks": 2,
    "duel_answer_seconds": 30,  # a round answered on the phones
    "quick_answer_seconds": 20,  # a snabbfråga
}
LABELS = {  # how the settings are named to people
    "steal_attempts": "Stölder per spelare",
    "steals_before_a_gift_locks": "Stölder innan ett paket låses",
    "duel_answer_seconds": "Sekunder att svara i en duell",
    "quick_answer_seconds": "Sekunder att svara på en snabbfråga",
}
LIMITS = {
    "steal_attempts": (1, 5),
    "steals_before_a_gift_locks": (1, 5),
    "duel_answer_seconds": (10, 120),
    "quick_answer_seconds": (10, 60),
}


def of(state: State) -> dict[str, int]:
    """What the game plays with: the defaults, with whatever has been changed on top."""
    return {**DEFAULTS, **state.get("settings", {})}


def change(state: State, changes: dict[str, Any]) -> State:
    """Only in the lobby, before anyone has stolen anything. Players already in get the new number of steals."""
    require(state["phase"] == "lobby", "Inställningarna går bara att ändra innan spelet har börjat.")
    require(isinstance(changes, dict) and changes, "Inga inställningar att ändra.")
    for name, value in changes.items():
        require(name in DEFAULTS, f"Det finns ingen inställning som heter {name}.")
        lowest, highest = LIMITS[name]
        is_a_whole_number = isinstance(value, int) and not isinstance(value, bool)
        require(is_a_whole_number and lowest <= value <= highest, f"{LABELS[name]}: välj ett heltal från {lowest} till {highest}.")
    new = copy.deepcopy(state)
    chosen = {**of(new), **changes}
    new["settings"] = {name: value for name, value in chosen.items() if value != DEFAULTS[name]}
    for player in new["players"].values():
        player["steal_attempts_left"] = chosen["steal_attempts"]
    return new
