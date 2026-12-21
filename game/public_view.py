"""What players and the big screen may see of the state. The host sees all of it.

Pure. This is the one place that enforces the secrecy rules:
- the category and task of a duel stay hidden until the duel starts;
- the answer of a round, and what the duelists answered, stay hidden until the round is closed;
- who voted is public, but not for whom until the vote is over;
- the guesses of a guesstimate round are sent with its answer, and the pages hold the result back
  until the big screen's count-up is over;
- the answer of a snabbfråga, and what each player answered, stay hidden until it is closed.
The banks and the tokens are not part of the state, so they cannot leak from here.
"""

from __future__ import annotations

import copy
from typing import Any

from game import awards, bets, duel, gift_names, powers, rounds, rules, settings

State = dict[str, Any]


def host_view(state: State) -> State:
    return copy.deepcopy(state)


def _public_gift(state: State, gift: dict[str, Any]) -> dict[str, Any]:
    return {**copy.deepcopy(gift), "name": gift_names.name_of(state, gift["number"])}


def public_view(state: State) -> dict[str, Any]:
    in_arrival_order = sorted(state["players"].values(), key=lambda player: player["number"])
    return {
        "phase": state["phase"],
        "turn": rules.who_is_up(state),
        "line": list(state["line"]),
        "players": [_public_player(player) for player in in_arrival_order],
        "gifts": [_public_gift(state, gift) for gift in sorted(state["gifts"].values(), key=lambda gift: gift["number"])],
        "steal": _public_steal(state["steal"]),
        "last_steal": copy.deepcopy(state["last_steal"]),
        "last_power": copy.deepcopy(state.get("last_power")),
        "last_done": copy.deepcopy(state.get("last_done")),
        "quick": _public_quick(state.get("quick")),
        "style": awards.style(state),
        "awards": awards.awards(state) if state["phase"] == rules.ENDED else None,
        "settings": settings.of(state),  # nothing secret: how long rounds last and how many steals there are
    }


def _public_quick(asked: dict[str, Any] | None) -> dict[str, Any] | None:
    """Who has answered is public at once. What they answered, and the answer, only when the question is closed."""
    if asked is None:
        return None
    is_closed = not asked["is_open"]
    answers = asked["answers"]
    return {
        "id": asked["id"],
        "subject": asked["subject"],
        "question": asked["question"],
        "options": list(asked["options"]),
        "is_open": asked["is_open"],
        "answer_by": asked["answer_by"],
        "answered": sorted(answers),
        "out_of_time": asked.get("out_of_time", False),
        "answer": asked["answer"] if is_closed else None,
        "answers": {player: given["value"] for player, given in answers.items()} if is_closed else None,
        "right": list(asked.get("right", [])),
        "first": asked.get("first"),
        "shown_until": asked.get("shown_until"),
        "points": {"right": awards.POINTS["quick_right"], "first": awards.POINTS["quick_first"]},
    }


def _public_player(player: dict[str, Any]) -> dict[str, Any]:
    """Which power a player holds is their secret. That they have used it is not: it was announced."""
    shown = {key: copy.deepcopy(value) for key, value in player.items() if key != "power"}
    shown["power_used"] = bool(player.get("power") and player["power"]["used"])
    return shown


def player_view(state: State, player_id: str) -> dict[str, Any]:
    """The public view plus which player this phone is."""
    view = public_view(state)
    view["you"] = {
        "id": player_id,
        "power": _own_power(state["players"].get(player_id, {})),
        "struck_out": _struck_out_for(state, player_id),
        "bet": ((state.get("steal") or {}).get("bets") or {}).get(player_id),
    }
    return view


def _own_power(player: dict[str, Any]) -> dict[str, Any] | None:
    power = player.get("power")
    if power is None:
        return None
    return {"kind": power["kind"], "used": power["used"], **powers.POWERS[power["kind"]]}


def _struck_out_for(state: State, player_id: str) -> list[str]:
    """The two wrong options a Fusklapp took away, for its user only."""
    steal = state.get("steal")
    current = steal and steal["duel"].get("round")
    return list(((current or {}).get("struck_out") or {}).get(player_id, []))


def _public_steal(steal: dict[str, Any] | None) -> dict[str, Any] | None:
    if steal is None:
        return None
    return {
        "id": steal["id"],
        "stealer": steal["stealer"],
        "owner": steal["owner"],
        "gift": steal["gift"],
        "animation": steal["animation"],
        "takeover_ends_at": steal["takeover_ends_at"],
        "category_chosen": duel.category_is_chosen(steal),
        "picker": steal.get("picker", steal["owner"]),
        "rematched": bool(steal.get("rematched")),
        "duel": _public_duel(steal["duel"]) if duel.duel_has_started(steal) else None,
        **_public_bets(steal),
    }


def _public_bets(steal: dict[str, Any]) -> dict[str, Any]:
    """Who has bet is public at once. On whom, only when betting has closed, so nobody can copy the room."""
    placed = steal.get("bets", {})
    still_open = bets.betting_is_open(steal)
    return {
        "betting_open": still_open,
        "bets_count": not bets.the_room_is_judging(steal),
        "betted": sorted(placed),
        "bets": None if still_open else dict(placed),
    }


def _public_duel(full: dict[str, Any]) -> dict[str, Any]:
    shown = {"kind": full["kind"], "status": full["status"], "winner": full["winner"]}
    decided_before_any_duel_was_picked = full["kind"] is None  # the host declared a winner by hand
    if decided_before_any_duel_was_picked:
        return shown | {"subject": None, "score": {}, "rounds_played": 0, "round": None, "closed_rounds": []}
    if full["kind"] == duel.STAGE:
        vote_is_over = full["status"] == duel.FINISHED
        return shown | {"task": dict(full["task"]), **_public_votes(full.get("votes", {}), shown_in_full=vote_is_over)}
    return shown | {
        "subject": full.get("subject"),
        "score": dict(full["score"]),
        "rounds_played": full["rounds_played"],
        "round": _public_round(full["round"], full["kind"]) if full["round"] else None,
        "closed_rounds": [_public_round(closed, full["kind"]) for closed in full["closed_rounds"]],
    }


def _public_votes(votes: dict[str, str], *, shown_in_full: bool) -> dict[str, Any]:
    """Who has voted is public at once, so the room can see who it waits for. For whom, only afterwards."""
    return {"voted": sorted(votes), "votes": dict(votes) if shown_in_full else None}


def _public_round(full: dict[str, Any], kind: str) -> dict[str, Any]:
    round_is_closed = not full["is_open"]
    answers = full.get("answers", {})
    crowd = full.get("crowd", {})
    return {
        "number": full["number"],
        "question": full["question"],
        "unit": full["unit"],
        "options": full.get("options"),
        "wait_ms": full.get("wait_ms"),
        "winner": full["winner"],
        "is_open": full["is_open"],
        "counted": full.get("counted", True),
        "answer": full["answer"] if round_is_closed else None,
        "answered": sorted(answers),
        "answer_by": full.get("answer_by"),
        "out_of_time": full.get("out_of_time", False),
        "crowd_answered": sorted(crowd),
        "crowd": {player: given["value"] for player, given in crowd.items()} if round_is_closed else None,
        "crowd_right": rounds.room_scorers(full, kind) if round_is_closed else [],
        "answers": {player: given["value"] for player, given in answers.items()} if round_is_closed else None,
        "passed": sorted(player for player, given in answers.items() if given.get("passed")) if round_is_closed else None,
        **_public_votes(full.get("votes", {}), shown_in_full=round_is_closed),
        "guesses": full.get("guesses"),
        "guesses_were_equally_close": full.get("guesses_were_equally_close", False),
        "count_up": full.get("count_up"),
        "cheated": sorted(full.get("struck_out", {})),
        **(_who_was_quicker(full) if round_is_closed else {}),
    }


def _who_was_quicker(full: dict[str, Any]) -> dict[str, Any]:
    """When both duelists were right, the first answer took the round: say so, and by how much."""
    answers = full.get("answers", {})
    right = {
        player: given["at"]
        for player, given in answers.items()
        if not given.get("passed") and full.get("answer") is not None and rounds.is_the_right_answer(given["value"], full["answer"])
    }
    both_were_right = len(right) == 2 and len(answers) == 2
    if not both_were_right:
        return {"right": sorted(right)}
    first, second = sorted(right.values())
    return {"right": sorted(right), "quicker_by": round(second - first, 1)}
