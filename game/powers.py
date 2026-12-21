"""Superkrafter: one secret power for every player, dealt when the game starts, used once.

Using one is public: the big screen announces it. Until then only its owner knows which power they hold.

Pure, like the rest of the rules.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from game import duel, rounds, rules
from game.errors import require

State = dict[str, Any]

SHIELD, FREEZE, CHEAT_SHEET, REMATCH, CHALLENGERS_PICK, SHUFFLE, SWAP = (
    "shield", "freeze", "cheat_sheet", "rematch", "challengers_pick", "shuffle", "swap",
)
FROZEN_FOR_STEALS = 2

# What the phones show. The title is what the big screen announces.
POWERS: dict[str, dict[str, str]] = {
    SHIELD: {"title": "Sköld", "text": "När någon försöker stjäla ditt paket: stoppa stölden innan duellen. Stöldförsöket är ändå förbrukat."},
    FREEZE: {"title": "Frys", "text": f"Frys valfritt paket. Det kan inte stjälas förrän {FROZEN_FOR_STEALS} stölder till är avgjorda."},
    CHEAT_SHEET: {"title": "Fusklapp", "text": "I en flervalsfråga i din duell: två fel svar försvinner, bara för dig."},
    REMATCH: {"title": "Revansch", "text": "Förlorade du en duell? Kräv omspel direkt, innan paketen flyttas."},
    CHALLENGERS_PICK: {"title": "Utmanarens val", "text": "När du stjäl: du väljer duell i stället för försvararen."},
    SHUFFLE: {"title": "Julkaos", "text": "Blanda alla paket mellan alla som har ett. Låsta och frysta paket ligger kvar."},
    SWAP: {"title": "Byteshandel", "text": "Byt paket mellan två andra spelare. Låsta och frysta paket kan inte bytas."},
}


# --- named conditions -------------------------------------------------------


def holds_unused(player: dict[str, Any], kind: str) -> bool:
    power = player.get("power")
    return power is not None and power["kind"] == kind and not power["used"]


def can_be_moved(state: State, gift: dict[str, Any]) -> bool:
    return not rules.gift_is_locked(state, gift) and not rules.gift_is_frozen(gift)


def nothing_is_being_stolen(state: State) -> bool:
    return rules.game_is_in_play(state) and not rules.a_steal_is_running(state)


# --- dealing ----------------------------------------------------------------


def start_with_powers(state: State, rng: random.Random) -> State:
    """The start, with every player dealt a power. Different powers for as long as there are any left."""
    started = rules.start(state, rng)
    in_arrival_order = sorted(started["players"].values(), key=lambda player: player["number"])
    deck: list[str] = []
    for player in in_arrival_order:
        if not deck:
            deck = list(POWERS)
            rng.shuffle(deck)
        player["power"] = {"kind": deck.pop(), "used": False}
    return started


# --- using one --------------------------------------------------------------


def use(
    state: State,
    player_id: str,
    kind: str,
    args: dict[str, Any],
    banks: dict[str, Any],
    rng: random.Random,
    now: float,
) -> State:
    player = rules.player_in(state, player_id)
    require(kind in POWERS, "Den superkraften finns inte.")
    require(holds_unused(player, kind), "Den superkraften har du inte, eller så har du redan använt den.")
    used_on = {
        SHIELD: _shield,
        FREEZE: _freeze,
        CHEAT_SHEET: _cheat_sheet,
        REMATCH: _rematch,
        CHALLENGERS_PICK: _challengers_pick,
        SHUFFLE: _shuffle,
        SWAP: _swap,
    }[kind](state, player_id, args, banks, rng, now)
    new = copy.deepcopy(used_on)
    new["players"][player_id]["power"]["used"] = True
    new["last_power"] = {
        "id": (state.get("last_power") or {}).get("id", 0) + 1,
        "player": player_id,
        "kind": kind,
        "title": POWERS[kind]["title"],
        "at": now,
        "target": args.get("gift") if kind == FREEZE else args.get("players") if kind == SWAP else None,
    }
    return new


def _shield(state, player_id, args, banks, rng, now):
    steal = duel.running_steal(state)
    require(steal["owner"] == player_id, "Skölden skyddar bara ditt eget paket när någon försöker stjäla det.")
    require(not duel.duel_has_started(steal), "Duellen har redan börjat. Skölden måste användas innan.")
    return rules.bounce_steal(state)


def _freeze(state, player_id, args, banks, rng, now):
    require(rules.game_is_in_play(state), "Spelet är inte igång.")
    gift = rules.gift_in(state, int(args.get("gift", 0)))
    being_stolen_now = rules.a_steal_is_running(state) and state["steal"]["gift"] == gift["number"]
    require(not being_stolen_now, "Det paketet stjäls just nu.")
    require(not rules.gift_is_locked(state, gift), "Det paketet är redan låst.")
    new = copy.deepcopy(state)
    new["gifts"][str(gift["number"])]["frozen_for_steals"] = FROZEN_FOR_STEALS
    return new


def _cheat_sheet(state, player_id, args, banks, rng, now):
    steal = rounds._open_round_of(state)
    current = steal["duel"]["round"]
    require(duel.is_duelist(steal, player_id), "Fusklappen fungerar bara i din egen duell.")
    require(bool(current.get("options")), "Fusklappen fungerar bara på flervalsfrågor.")
    require(player_id not in current["answers"], "Du har redan svarat.")
    wrong = [option for option in current["options"] if option != current["answer"]]
    new = copy.deepcopy(state)
    new["steal"]["duel"]["round"].setdefault("struck_out", {})[player_id] = rng.sample(wrong, min(2, len(wrong)))
    return new


def _rematch(state, player_id, args, banks, rng, now):
    steal = duel.running_steal(state)
    require(duel.is_duelist(steal, player_id), "Revansch gäller bara din egen duell.")
    require(duel.duel_is_finished(steal), "Revansch kan bara krävas när duellen är avgjord.")
    require(steal["duel"]["winner"] != player_id, "Du vann ju! Revansch mot dig själv?")
    require(not steal.get("rematched"), "Den här duellen har redan spelats om.")
    category = duel.category_of(steal["duel"])
    restarted = copy.deepcopy(state)
    restarted["steal"]["rematched"] = True
    chosen = duel.choose_category(_back_to_choosing(restarted), category, banks, rng)
    started = duel.begin_duel(chosen, banks, now)
    is_played_in_rounds = started["steal"]["duel"]["kind"] in duel.ROUND_KINDS
    return rounds.open_round(started, banks, rng, now) if is_played_in_rounds else started


def _back_to_choosing(state: State) -> State:
    state["steal"]["duel"] = duel.not_yet_chosen()
    return state


def _challengers_pick(state, player_id, args, banks, rng, now):
    steal = duel.running_steal(state)
    require(steal["stealer"] == player_id, "Utmanarens val fungerar bara när det är du som stjäl.")
    require(not duel.duel_has_started(steal), "Duellen har redan börjat.")
    new = copy.deepcopy(state)
    new["steal"]["picker"] = player_id
    return new


def _shuffle(state, player_id, args, banks, rng, now):
    require(nothing_is_being_stolen(state), "Vänta tills stölden är klar.")
    movable = sorted((gift for gift in state["gifts"].values() if can_be_moved(state, gift)), key=lambda gift: gift["number"])
    require(len(movable) >= 2, "Det finns för få paket att blanda.")
    holders = [gift["holder"] for gift in movable]
    shuffled = list(holders)
    for _ in range(20):  # try for a mix where somebody's gift actually changes hands
        rng.shuffle(shuffled)
        if shuffled != holders:
            break
    new = copy.deepcopy(state)
    for gift, new_holder in zip(movable, shuffled):
        new["gifts"][str(gift["number"])]["holder"] = new_holder
        new["players"][new_holder]["gift"] = gift["number"]
    return new


def _swap(state, player_id, args, banks, rng, now):
    require(nothing_is_being_stolen(state), "Vänta tills stölden är klar.")
    chosen = list(args.get("players") or [])
    require(len(chosen) == 2 and chosen[0] != chosen[1], "Välj två olika spelare.")
    require(player_id not in chosen, "Byteshandeln är för två andra. Du får inte byta med dig själv.")
    first, second = (rules.player_in(state, chosen_id) for chosen_id in chosen)
    require(rules.holds_a_gift(first) and rules.holds_a_gift(second), "Båda måste ha ett paket.")
    first_gift, second_gift = state["gifts"][str(first["gift"])], state["gifts"][str(second["gift"])]
    require(can_be_moved(state, first_gift) and can_be_moved(state, second_gift), "Låsta och frysta paket kan inte bytas.")
    new = copy.deepcopy(state)
    new["gifts"][str(first_gift["number"])]["holder"] = second["id"]
    new["gifts"][str(second_gift["number"])]["holder"] = first["id"]
    new["players"][first["id"]]["gift"] = second_gift["number"]
    new["players"][second["id"]]["gift"] = first_gift["number"]
    return new
