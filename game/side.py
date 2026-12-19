"""Sidospelet: Bläckstrecket, played on the big screen and steered from the phones.

It is kept apart from Secret Santa. It reads who the players are and whether a game of Secret Santa is running,
and it writes nothing into that game's state. Its points never reach stilpoängen, the end screen or kvällens bild.

The big screen runs the pens and judges the crashes; these rules decide who is in, when a round starts, and what
a round is worth. Time and randomness are passed in, as everywhere in `game/`.

Pure.
"""

from __future__ import annotations

import copy
from typing import Any

from game.errors import require

LOBBY, COUNTDOWN, RUNNING, RESULTS = "lobby", "countdown", "running", "results"
COUNTDOWN_SECONDS = 5.0
RESULTS_SECONDS = 5.0
LONGEST_ROUND_SECONDS = 240.0  # a big screen that never reports back does not hold the room forever
ROUNDS_PER_MATCH = 5
FEWEST_PLAYERS = 2
MOST_PLAYERS = 6

Side = dict[str, Any]


def new_side(table: dict[str, int] | None = None) -> Side:
    """Closed until a phone opens it. The evening's table of match wins carries over, keyed by name."""
    return {
        "open": False,
        "phase": LOBBY,
        "members": {},  # player_id -> {"holding": bool, "rtt": ms or None, "secure": over https}
        "phase_ends": None,
        "round": None,  # {"id", "players", "key", "seed", "started_at"}
        "next_round_id": 1,
        "match": new_match(),
        "table": dict(table or {}),  # name -> matches won tonight
        "last_result": None,
        "notice": None,  # one line for the screen, such as why a countdown came to nothing
    }


def new_match() -> dict[str, Any]:
    return {"rounds_played": 0, "points": {}}


def may_open(santa_phase: str) -> bool:
    """Only before Secret Santa starts and after it has ended. During the gifts, the gifts come first."""
    return santa_phase in ("lobby", "ended")


def join(side: Side, player_id: str, santa_phase: str) -> Side:
    require(may_open(santa_phase), "Sidospelet går bara före och efter julklapparna.")
    new = copy.deepcopy(side)
    new["open"] = True
    new["members"].setdefault(player_id, {"holding": False, "rtt": None, "secure": False})
    return new


def leave(side: Side, player_id: str) -> Side:
    """The last one out closes it, and a round still running is dropped without points."""
    new = copy.deepcopy(side)
    new["members"].pop(player_id, None)
    if not new["members"]:
        return close(new)
    return new


def close(side: Side) -> Side:
    """Back to Secret Santa. The table of match wins stays; the match in progress does too."""
    new = copy.deepcopy(side)
    new.update(open=False, phase=LOBBY, members={}, phase_ends=None, round=None, notice=None)
    return new


def member_in(side: Side, player_id: str) -> None:
    require(side["open"] and player_id in side["members"], "Öppna sidospelet först.")


def hold(side: Side, player_id: str, holding: bool, rtt: object = None, secure: bool = False) -> Side:
    """A thumb on the screen or off it. Whoever is holding when the countdown ends is in the round.

    The phone's round trip comes along, and whether it came over https (the tilt controller), so the big screen
    can show the two apart.
    """
    member_in(side, player_id)
    new = copy.deepcopy(side)
    member = new["members"][player_id]
    member["holding"] = bool(holding)
    if isinstance(rtt, (int, float)) and 0 <= rtt < 10_000:
        member["rtt"] = round(float(rtt))
        member["secure"] = bool(secure)
    return new


def go(side: Side, player_id: str, now: float) -> Side:
    """Anyone in it starts the countdown. There is no host."""
    member_in(side, player_id)
    require(side["phase"] in (LOBBY, RESULTS), "En omgång är redan på gång.")
    require(len(side["members"]) >= FEWEST_PLAYERS, "Ni behöver vara minst två.")
    new = copy.deepcopy(side)
    new.update(phase=COUNTDOWN, phase_ends=now + COUNTDOWN_SECONDS, notice=None, last_result=None)
    return new


def tick(side: Side, now: float, santa_phase: str, key: str, seed: int) -> Side:
    """What the clock moves on: the countdown ending, the results going away, a round that never came back.

    `key` and `seed` are fresh for every call; they are only used when a round starts.
    """
    if not side["open"]:
        return side
    if not may_open(santa_phase):
        return close(side)
    is_due = side["phase_ends"] is not None and now >= side["phase_ends"]
    if not is_due:
        return side
    if side["phase"] == COUNTDOWN:
        return _start_round(side, now, key, seed)
    if side["phase"] == RESULTS:
        new = copy.deepcopy(side)
        new.update(phase=LOBBY, phase_ends=None)
        return new
    if side["phase"] == RUNNING:
        return _drop_round(side, "Omgången kom aldrig tillbaka från tv:n. Kör igen.")
    return side


def _start_round(side: Side, now: float, key: str, seed: int) -> Side:
    holding = [player_id for player_id, member in side["members"].items() if member["holding"]][:MOST_PLAYERS]
    new = copy.deepcopy(side)
    if len(holding) < FEWEST_PLAYERS:
        new.update(phase=LOBBY, phase_ends=None, notice="För få höll tummen på skärmen. Kör igen.")
        return new
    new["round"] = {"id": new["next_round_id"], "players": holding, "key": key, "seed": seed, "started_at": now}
    new["next_round_id"] += 1
    new.update(phase=RUNNING, phase_ends=now + LONGEST_ROUND_SECONDS)
    return new


def _drop_round(side: Side, notice: str) -> Side:
    new = copy.deepcopy(side)
    new.update(phase=LOBBY, phase_ends=None, round=None, notice=notice)
    return new


def points_for(order: list[list[str]]) -> dict[str, int]:
    """One point for every player who went out before you. Those out at the same moment score the same."""
    points = {}
    out_before = 0
    for group in order:
        for player_id in group:
            points[player_id] = out_before
        out_before += len(group)
    return points


def result(side: Side, key: object, order: object, now: float, names: dict[str, str]) -> Side:
    """The big screen reports how the round went: groups of players, the first out first, the winner last.

    `aborted` rounds (the screen was reloaded) are sent as an empty order and score nothing.
    """
    require(side["phase"] == RUNNING and side["round"] is not None, "Ingen omgång är igång.")
    require(isinstance(key, str) and key == side["round"]["key"], "Fel nyckel för omgången.")
    if order == []:
        return _drop_round(side, "Omgången avbröts. Kör igen.")
    require(isinstance(order, list) and all(isinstance(group, list) for group in order), "Ogiltigt resultat.")
    reported = [player_id for group in order for player_id in group]
    in_the_round = side["round"]["players"]
    require(sorted(reported) == sorted(in_the_round), "Resultatet stämmer inte med vilka som var med.")

    new = copy.deepcopy(side)
    points = points_for(order)
    match = new["match"]
    for player_id, scored in points.items():
        match["points"][player_id] = match["points"].get(player_id, 0) + scored
    match["rounds_played"] += 1

    match_winners: list[str] = []
    if match["rounds_played"] >= ROUNDS_PER_MATCH:
        best = max(match["points"].values())
        match_winners = [player_id for player_id, total in match["points"].items() if total == best]
        for player_id in match_winners:
            name = names.get(player_id, player_id)
            new["table"][name] = new["table"].get(name, 0) + 1

    new["last_result"] = {
        "round": side["round"]["id"],
        "order": order,
        "points": points,
        "match_points": dict(match["points"]),
        "round_of_match": match["rounds_played"],
        "match_winners": match_winners,
    }
    if match_winners:
        new["match"] = new_match()
    new.update(phase=RESULTS, phase_ends=now + RESULTS_SECONDS, round=None)
    return new


def view(side: Side, players: dict[str, dict[str, Any]], *, for_the_screen: bool) -> dict[str, Any]:
    """What the pages see. Only the big screen gets the round's key, since only it may report the result."""
    shown = copy.deepcopy({key: value for key, value in side.items() if key not in ("next_round_id",)})
    if shown["round"] and not for_the_screen:
        shown["round"].pop("key", None)
    shown["people"] = {
        player_id: {"name": player["name"], "selfie": player.get("selfie")}
        for player_id, player in players.items()
    }
    shown["median_rtt"] = _median_rtt(side, secure=False)
    shown["median_rtt_https"] = _median_rtt(side, secure=True)
    return shown


def _median_rtt(side: Side, *, secure: bool) -> int | None:
    rtts = sorted(
        member["rtt"] for member in side["members"].values()
        if member["rtt"] is not None and bool(member.get("secure")) == secure
    )
    return rtts[len(rtts) // 2] if rtts else None
