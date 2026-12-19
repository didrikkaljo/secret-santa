"""Reactions: the players who are not on stage throw emojis at the big screen.

A reaction is not part of the game. It changes no state, is never saved, and reaches only the big screen.
A player may send one every half second, so a thumb on a button cannot flood the room.

Pure.
"""

from __future__ import annotations

REACTIONS = ("😂", "👏", "🔥", "😱", "🙄", "💀", "🎅")
SECONDS_BETWEEN_REACTIONS = 0.5


def is_a_reaction(emoji: object) -> bool:
    return emoji in REACTIONS


def may_react_again(last_sent_at: float | None, now: float) -> bool:
    return last_sent_at is None or now - last_sent_at >= SECONDS_BETWEEN_REACTIONS
