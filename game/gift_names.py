"""Nicknames for the gifts, so the room says "Det som mest är tejp" instead of "paket 3".

The names guess wildly at what is inside and need not match it. A game shuffles them once at the start; a gift
takes the name at its number. A game saved before there were names uses the list as it stands.
"""

from __future__ import annotations

import random
from typing import Any

NAMES = [
    "Det mjuka som säkert inte är strumpor",
    "Det som skramlade redan i affären",
    "Det som bara mormor skulle uppskatta",
    "Det tunga som ingen vill bära hem",
    "Det som mest är tejp",
    "Det som slogs in i bilen hit",
    "Det som köptes på macken i morse",
    "Det som tickar fast det inte är en klocka",
    "Det lilla som kostade mest",
    "Det som vann över omslagspappret",
    "Det som byts i januari",
    "Det tomten ångrar",
    "Det som låter dyrt men inte var det",
    "Det som var helt för en timme sedan",
    "Det som alla låtsas vilja ha",
    "Det som alla vill ha och ingen får behålla",
    "Det som köptes i strategiskt syfte",
    "Det som var en present redan förra julen",
    "Det bokformade som inte är en bok",
    "Det bokformade som är en bok",
    "Det någon chansade på i sista minuten",
    "Det som glittrar ända till påsk",
    "Det som har en bruksanvisning på tyska",
    "Det som alla redan har skakat",
    "Det som luktar konstigt genom papperet",
    "Det fyrkantiga där en bit saknas",
    "Det som egentligen är grannens",
    "Det med prislappen kvar",
    "Det där rosetten är det finaste",
    "Det som rörde sig nyss",
]


def shuffled(rng: random.Random) -> list[str]:
    names = list(NAMES)
    rng.shuffle(names)
    return names


def name_of(state: dict[str, Any], number: int) -> str:
    names = state.get("gift_names") or NAMES
    has_a_name = 1 <= number <= len(names)
    return names[number - 1] if has_a_name else f"Paket {number}"
