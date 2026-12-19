"""Stilpoäng and the evening's awards: something to win besides the gifts.

Everything is counted from state["log"], the record of every settled steal, so it needs no clock and no extra moves.
The points add up during the game and the big screen shows the leaders; the awards are handed out on the end screen.

Pure.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

State = dict[str, Any]

POINTS = {
    "stolen": 2,  # took a gift in a duel
    "defended": 2,  # kept one
    "revenge": 3,  # extra, for winning back a gift this owner once stole from you
    "shielded": 1,  # a Sköld that bounced a steal
    "stage_vote": 1,  # each vote from the room in a stage duel
    "quick": 1,  # a reaction under QUICK_REACTION_MS
    "hattrick": 3,  # three duels won in a row
    "right_bet": 1,  # backed the winner of a duel you were watching
    "room_right": 1,  # each round answered right (or guessed closest) from the room
    "quick_right": 1,  # a snabbfråga answered right
    "quick_first": 1,  # extra, for the first right answer to a snabbfråga
}
QUICK_REACTION_MS = 250
HATTRICK = 3


def duel_winner(settled: dict[str, Any]) -> str | None:
    """None for a steal that ended on a Sköld: no duel was played."""
    if settled["shielded"]:
        return None
    return settled["stealer"] if settled["stealer_won"] else settled["owner"]


def style(state: State) -> dict[str, Any]:
    """Points per player, and each player's current run of duels won in a row."""
    points: Counter[str] = Counter({player_id: 0 for player_id in state["players"]})
    in_a_row: Counter[str] = Counter()
    for settled in state.get("log", []):
        stealer, owner = settled["stealer"], settled["owner"]
        if settled["shielded"]:
            points[owner] += POINTS["shielded"]
            continue
        winner = duel_winner(settled)
        loser = owner if winner == stealer else stealer
        points[winner] += POINTS["stolen"] if winner == stealer else POINTS["defended"]
        if settled["revenge"]:
            points[stealer] += POINTS["revenge"]
        for chosen in settled["stage_votes"].values():
            points[chosen] += POINTS["stage_vote"]
        for player_id, reaction_ms in settled["fastest_reaction"].items():
            if reaction_ms < QUICK_REACTION_MS:
                points[player_id] += POINTS["quick"]
        for bettor, backed in settled.get("bets", {}).items():
            if backed == winner:
                points[bettor] += POINTS["right_bet"]
        for player_id, rounds_right in settled.get("room_right", {}).items():
            points[player_id] += POINTS["room_right"] * rounds_right
        in_a_row[winner] += 1
        in_a_row[loser] = 0
        if in_a_row[winner] == HATTRICK:
            points[winner] += POINTS["hattrick"]
    for asked in state.get("quick_log", []):
        for player_id in asked["right"]:
            points[player_id] += POINTS["quick_right"]
        if asked["first"] is not None:
            points[asked["first"]] += POINTS["quick_first"]
    known = set(state["players"])
    return {
        "points": {player_id: score for player_id, score in points.items() if player_id in known},
        "in_a_row": {player_id: run for player_id, run in in_a_row.items() if player_id in known and run},
    }


def awards(state: State) -> list[dict[str, Any]]:
    """The awards anyone has earned. Ties share an award. An award nobody earned is left out."""
    log = state.get("log", [])
    duels = [settled for settled in log if not settled["shielded"]]
    attempts = Counter(settled["stealer"] for settled in log)
    stolen = Counter(settled["stealer"] for settled in duels if settled["stealer_won"])
    lost_a_gift = Counter(settled["owner"] for settled in duels if settled["stealer_won"])
    defended = Counter(settled["owner"] for settled in duels if not settled["stealer_won"])
    stage_votes = Counter(chosen for settled in duels for chosen in settled["stage_votes"].values())
    revenges = Counter(settled["stealer"] for settled in duels if settled["revenge"])
    right_bets: Counter[str] = Counter()
    wrong_bets: Counter[str] = Counter()
    for settled in duels:
        for bettor, backed in settled.get("bets", {}).items():
            (right_bets if backed == duel_winner(settled) else wrong_bets)[bettor] += 1
    fastest = {}
    for settled in duels:
        for player_id, reaction_ms in settled["fastest_reaction"].items():
            fastest[player_id] = min(reaction_ms, fastest.get(player_id, reaction_ms))
    room_right: Counter[str] = Counter()
    for settled in duels:
        room_right.update(settled.get("room_right", {}))
    quick_right = Counter(player_id for asked in state.get("quick_log", []) for player_id in asked["right"])
    never_tried = [player_id for player_id in state["players"] if attempts[player_id] == 0]

    def most(counts: Counter[str]) -> list[str]:
        top = max(counts.values(), default=0)
        return sorted(player_id for player_id, count in counts.items() if count == top and count > 0 and player_id in state["players"])

    quickest = min(fastest.values(), default=None)
    handed_out = [
        ("🦹", "Kvällens tjuv", most(stolen), "flest lyckade stölder"),
        ("🤑", "Mest girig", most(attempts), "flest stöldförsök"),
        ("😭", "Största offret", most(lost_a_gift), "blev av med flest paket"),
        ("🧱", "Försvarsmuren", most(defended), "försvarade sitt paket flest gånger"),
        ("🎭", "Kvällens skådespelare", most(stage_votes), "flest röster i scendueller"),
        ("⚡", "Snabbast i stan", sorted(p for p, ms in fastest.items() if ms == quickest and p in state["players"]),
         f"reagerade på {round(quickest)} ms" if quickest is not None else ""),
        ("😈", "Hämnaren", most(revenges), "snodde tillbaka sitt eget paket"),
        ("🔮", "Kvällens orakel", most(right_bets), "satsade rätt flest gånger"),
        ("🐴", "Satsade på fel häst", most(wrong_bets), "satsade fel flest gånger"),
        ("🤓", "Soffexperten", most(room_right), "flest rätt från publiken"),
        ("💡", "Snabbtänkt", most(quick_right), "flest rätt på snabbfrågorna"),
        ("🕊️", "Pacifisten", sorted(never_tried) if log else [], "försökte aldrig stjäla något"),
    ]
    return [
        {"icon": icon, "title": title, "players": winners, "why": why}
        for icon, title, winners, why in handed_out
        if winners
    ]
