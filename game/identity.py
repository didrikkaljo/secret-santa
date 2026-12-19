"""Which phone is which player.

A player is a record in the game state; a phone holds only a token that points
at it. Tokens live outside the game state on purpose: undoing a game change
must never log a phone out, and tokens must never reach the public view.
"""

from __future__ import annotations

import copy
import secrets
from typing import Any, Callable

from game.errors import require

Identity = dict[str, Any]


def _new_token() -> str:
    return secrets.token_urlsafe(24)


def _new_rejoin_code() -> str:
    return secrets.token_urlsafe(9)


def new_identity() -> Identity:
    return {"tokens": {}, "rejoin_codes": {}}


def player_for_token(identity: Identity, token: str | None) -> str | None:
    return identity["tokens"].get(token) if token else None


def issue_token(
    identity: Identity, player_id: str, new_token: Callable[[], str] = _new_token
) -> tuple[Identity, str]:
    new = copy.deepcopy(identity)
    token = new_token()
    new["tokens"][token] = player_id
    return new, token


def issue_rejoin_code(
    identity: Identity, player_id: str, new_code: Callable[[], str] = _new_rejoin_code
) -> tuple[Identity, str]:
    """What the host's rejoin QR carries. A new code replaces the player's earlier one."""
    new = copy.deepcopy(identity)
    _drop_entries_of(new["rejoin_codes"], player_id)
    code = new_code()
    new["rejoin_codes"][code] = player_id
    return new, code


def redeem_rejoin_code(
    identity: Identity, code: str, new_token: Callable[[], str] = _new_token
) -> tuple[Identity, str, str]:
    """Moves the player to the device that scanned the code: one use, and the old device is out."""
    require(code in identity["rejoin_codes"], "Koden fungerar inte. Be värden om en ny.")
    new = copy.deepcopy(identity)
    player_id = new["rejoin_codes"].pop(code)
    _drop_entries_of(new["tokens"], player_id)
    token = new_token()
    new["tokens"][token] = player_id
    return new, player_id, token


def forget_player(identity: Identity, player_id: str) -> Identity:
    new = copy.deepcopy(identity)
    _drop_entries_of(new["tokens"], player_id)
    _drop_entries_of(new["rejoin_codes"], player_id)
    return new


def _drop_entries_of(entries: dict[str, str], player_id: str) -> None:
    for key in [key for key, owner in entries.items() if owner == player_id]:
        del entries[key]
