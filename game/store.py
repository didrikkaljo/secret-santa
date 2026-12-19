"""Files on disk: photos, the tokens, and one file per state change.

Every change to the game is written as its own file in data/states/, named by
its number and what happened (000042-ada-unwrapped-gift-3.json). Nothing is
ever overwritten or deleted there, so the game can be rewound to any change,
also after a restart.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import secrets
from pathlib import Path
from typing import Any

from game.errors import RuleError, require

EXTENSION_OF = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
CONTENT_TYPE_OF = {extension: media_type for media_type, extension in EXTENSION_OF.items()}
MAX_PHOTO_BYTES = 6 * 1024 * 1024
SAVED_PHOTO_NAME = re.compile(r"^[0-9a-f]{24}\.(jpg|png|webp)$")


def save_photo(folder: Path, data_url: object) -> str:
    """Saves a photo the browser sent as a data URL and returns its file name.

    The name is random, so a photo's address cannot be guessed from a player or a gift number.
    """
    is_a_base64_data_url = (
        isinstance(data_url, str) and data_url.startswith("data:") and ";base64," in data_url
    )
    require(is_a_base64_data_url, "Ta ett foto först.")
    header, encoded = data_url.split(";base64,", 1)
    media_type = header.removeprefix("data:")
    require(media_type in EXTENSION_OF, "Det där gick inte att läsa som en bild. Ta ett nytt foto.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise RuleError("Fotot kom inte fram helt. Försök igen.") from error
    require(len(raw) > 0, "Fotot är tomt. Försök igen.")
    require(len(raw) <= MAX_PHOTO_BYTES, "Fotot är för stort. Prova ett annat.")

    name = f"{secrets.token_hex(12)}.{EXTENSION_OF[media_type]}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(raw)
    return name


def saved_photo(folder: Path, name: str) -> tuple[Path, str] | None:
    """The path and content type of a saved photo, or None for anything that is not one."""
    if not SAVED_PHOTO_NAME.match(name):
        return None
    path = folder / name
    if not path.is_file():
        return None
    return path, CONTENT_TYPE_OF[name.rsplit(".", 1)[1]]


def save_json(path: Path, data: Any) -> None:
    """Writes the whole file or nothing: a crash mid-write leaves the last good file in place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_suffix(path.suffix + ".tmp")
    unfinished.write_text(json.dumps(data), encoding="utf-8")
    os.replace(unfinished, path)


def load_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _file_name_for(change: dict[str, Any]) -> str:
    what_happened = re.sub(r"[^a-z0-9]+", "-", change["label"].lower()).strip("-")[:60]
    return f"{change['id']:06d}-{what_happened}.json"


def record_state(folder: Path, change: dict[str, Any], state: Any) -> None:
    """Writes the state as it is right after `change` (id, label, at, minor)."""
    save_json(folder / _file_name_for(change), {**change, "state": state})


def recorded_changes(folder: Path) -> list[dict[str, Any]]:
    """Every recorded change, oldest first, without the states themselves."""
    if not folder.is_dir():
        return []
    changes = []
    for path in sorted(folder.glob("[0-9]*.json")):
        recorded = load_json(path)
        changes.append({key: recorded[key] for key in ("id", "label", "at", "minor")})
    return changes


def recorded_state(folder: Path, change_id: int) -> Any | None:
    """The state right after that change, or None when no such change was recorded."""
    matches = sorted(folder.glob(f"{change_id:06d}-*.json"))
    return load_json(matches[0])["state"] if matches else None
