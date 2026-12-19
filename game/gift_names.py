"""Nicknames for the gifts, so the room says "Det som skramlar" instead of "paket 3".

The names guess wildly at what is inside and need not match it. A game shuffles them once at the start; a gift
takes the name at its number. A game saved before there were names uses the list as it stands.
"""

from __future__ import annotations

import random
from typing import Any

NAMES = [
    "Det misstänkt mjuka",
    "Det som skramlar",
    "Mormors favorit",
    "Det oroväckande tunga",
    "Det med för mycket tejp",
    "Det som säkert är strumpor",
    "Fyndet från bensinmacken",
    "Det som tickar",
    "Det lilla men farliga",
    "Det som inte gick att slå in",
    "Det som borde ha ett kvitto",
    "Tomtens misstag",
    "Det som låter dyrt",
    "Det ömtåliga",
    "Det som ingen vill ha",
    "Det som alla vill ha",
    "Det hemliga vapnet",
    "Det som legat i garderoben sedan 2019",
    "Det som definitivt inte är en bok",
    "Det som definitivt är en bok",
    "Julens största chansning",
    "Det glittriga",
    "Det som väger mer än det ser ut",
    "Det som inte får skakas",
    "Det som luktar lite konstigt",
    "Det fyrkantiga mysteriet",
    "Grannens paket",
    "Det som var på rea",
    "Det med rosetten",
    "Det som kanske lever",
]


def shuffled(rng: random.Random) -> list[str]:
    names = list(NAMES)
    rng.shuffle(names)
    return names


def name_of(state: dict[str, Any], number: int) -> str:
    names = state.get("gift_names") or NAMES
    has_a_name = 1 <= number <= len(names)
    return names[number - 1] if has_a_name else f"Paket {number}"
