"""The animated Christmas figures a player can be instead of a selfie.

Each is an SVG in static/figures/ that loops on its own. A player who picks one gets `figure-<key>.svg` as their
selfie, so every page, the takeovers and Kvällens bild show it the way they show a photo: from /photos/.
"""

from __future__ import annotations

import re
from pathlib import Path

FIGURES = {
    "tomten": "Tomten",
    "pepparkakan": "Pepparkakan",
    "snogubben": "Snögubben",
    "rudolf": "Rudolf",
    "pingvinen": "Pingvinen",
    "nissen": "Nissen",
    "granen": "Granen",
    "paketet": "Paketet",
}
FOLDER = Path(__file__).resolve().parent.parent / "static" / "figures"
FIGURE_PHOTO_NAME = re.compile(r"^figure-([a-z]+)\.svg$")


def is_a_figure(key: object) -> bool:
    return isinstance(key, str) and key in FIGURES


def photo_name(key: str) -> str:
    return f"figure-{key}.svg"


def file_for(photo: str) -> Path | None:
    """The SVG behind a figure's photo name, or None for anything that is not one."""
    named = FIGURE_PHOTO_NAME.match(photo)
    if not named or not is_a_figure(named.group(1)):
        return None
    return FOLDER / f"{named.group(1)}.svg"
