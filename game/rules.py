"""Game state and the moves players can make.

Pure: no I/O, no clock, no global randomness. Every move takes a state and
returns a new state, or raises RuleError and changes nothing. The state is
plain JSON-able data so it can be saved, reloaded and rolled back as it is.

A player's number is the order they arrived in and never changes.
The line is the turn order. It is shuffled when the game starts and always holds
exactly the players who still have a gift to unwrap; the first one is up.
A gift's number is the order it was unwrapped in.
"""

from __future__ import annotations

import copy
import random
from typing import Any

from game import bets, duel, gift_names, quick, rounds, settings
from game.errors import require

State = dict[str, Any]
Player = dict[str, Any]

LOBBY, PICKING, LAST_CALL, ENDED = "lobby", "picking", "last_call", "ended"

MAX_NAME_LENGTH = 24
MIN_PLAYERS_TO_START = 2

# Length of each takeover in static/challenger.js, which fades out afterwards.
TAKEOVER_SECONDS = {
    "shatter": 4.4,
    "versus": 4.6,
    "alert": 4.6,
    "spotlight": 5.3,
    "glitch": 4.7,
    "hyperspeed": 4.4,
    "sleigh": 4.6,
    "gift": 4.6,
    "naughty": 4.8,
}
TAKEOVER_FADE_OUT_SECONDS = 0.45


def new_game() -> State:
    return {
        "phase": LOBBY,
        "players": {},
        "gifts": {},
        "line": [],
        "next_number": 1,
        "next_player_seq": 1,
        "steal": None,
        "last_steal": None,
        "next_steal_id": 1,
        "used_task_ids": [],
        "used_animals": [],
        "used_trivia_ids": [],
        "log": [],  # every settled steal, oldest first: what style points and the awards are counted from
        "quick": None,  # the latest snabbfråga, open or closed
        "quick_log": [],  # who was right on every closed snabbfråga
    }


# --- named conditions -------------------------------------------------------


def holds_a_gift(player: Player) -> bool:
    return player["gift"] is not None


def has_steal_attempt_left(player: Player) -> bool:
    return player["steal_attempts_left"] > 0


def gift_is_locked(state: State, gift: dict[str, Any]) -> bool:
    return gift.get("times_stolen", 0) >= settings.of(state)["steals_before_a_gift_locks"]


def gift_is_frozen(gift: dict[str, Any]) -> bool:
    """The Frys power: no steal on it until that many steals have been settled."""
    return gift.get("frozen_for_steals", 0) > 0


def persona_is_taken(state: State, persona_id: str) -> bool:
    return any((player.get("persona") or {}).get("id") == persona_id for player in state["players"].values())


def nobody_can_steal_any_more(state: State) -> bool:
    return not any(has_steal_attempt_left(player) for player in state["players"].values())


def a_steal_is_running(state: State) -> bool:
    return state["steal"] is not None


def game_is_in_play(state: State) -> bool:
    return state["phase"] in (PICKING, LAST_CALL)


def who_is_up(state: State) -> str | None:
    someone_is_waiting = game_is_in_play(state) and bool(state["line"])
    return state["line"][0] if someone_is_waiting else None


def is_players_turn(state: State, player_id: str) -> bool:
    return who_is_up(state) == player_id


def every_gift_is_unwrapped(state: State) -> bool:
    return not state["line"]


def name_is_taken(state: State, name: str, *, by_other_than: str | None = None) -> bool:
    return any(
        player["name"].casefold() == name.casefold()
        for player in state["players"].values()
        if player["id"] != by_other_than
    )


# --- lookups ----------------------------------------------------------------


def player_in(state: State, player_id: str) -> Player:
    require(player_id in state["players"], "Den spelaren är inte med i spelet.")
    return state["players"][player_id]


def gift_in(state: State, gift_number: int) -> dict[str, Any]:
    require(str(gift_number) in state["gifts"], "Det paketet ligger inte på bordet än.")
    return state["gifts"][str(gift_number)]


def next_free_gift_number(state: State) -> int:
    number = 1
    while str(number) in state["gifts"]:
        number += 1
    return number


def clean_name(name: str) -> str:
    cleaned = " ".join(str(name).split())
    require(bool(cleaned), "Skriv ett namn.")
    require(len(cleaned) <= MAX_NAME_LENGTH, f"Namnet får vara högst {MAX_NAME_LENGTH} tecken.")
    return cleaned


# --- helpers that change a state in place (only ever called on a copy) ------


def hand_gift_over(state: State, gift_number: int, taker_id: str) -> None:
    """Rule 5. Shared by a won steal and the host moving a gift."""
    gift = state["gifts"][str(gift_number)]
    giver = state["players"][gift["holder"]]
    taker = state["players"][taker_id]

    taker_holds_no_gift = not holds_a_gift(taker)
    if taker_holds_no_gift:
        takers_place_in_line = state["line"].index(taker_id)
        state["line"][takers_place_in_line] = giver["id"]
        giver["gift"] = None
    else:
        gift_given_back = state["gifts"][str(taker["gift"])]
        gift_given_back["holder"] = giver["id"]
        giver["gift"] = gift_given_back["number"]

    gift["holder"] = taker_id
    taker["gift"] = gift_number


# --- moves ------------------------------------------------------------------


def add_player(state: State, name: str, selfie: str | None, persona: dict[str, Any] | None = None) -> tuple[State, str]:
    joins_as_a_persona = persona is not None
    name = persona["name"] if joins_as_a_persona else clean_name(name)  # the narrator's lines count on the real name
    require(state["phase"] != ENDED, "Spelet är slut.")
    require(persona is None or not persona_is_taken(state, persona["id"]), f"{persona and persona['name']} är redan med.")
    require(
        not name_is_taken(state, name),
        "Det namnet är redan med i spelet. Be värden om en kod för att komma in igen.",
    )
    new = copy.deepcopy(state)
    player_id = f"p{new['next_player_seq']}"
    new["next_player_seq"] += 1
    new["players"][player_id] = {
        "id": player_id,
        "name": name,
        "selfie": selfie,
        "number": new["next_number"],
        "gift": None,
        "steal_attempts_left": settings.of(state)["steal_attempts"],
        "persona": persona,
        "power": None,
    }
    new["next_number"] += 1
    joined_after_the_start = game_is_in_play(new)
    if joined_after_the_start:
        new["line"].append(player_id)
    return new, player_id


def join(state: State, name: str, selfie: str | None, persona: dict[str, Any] | None = None) -> tuple[State, str]:
    """Rule 1. Joining after the start puts the player last in line. Whoever joins as a persona goes by the persona's
    name, whatever name the phone sends; without personas the player picks a name."""
    require(bool(selfie), "Ta en selfie för att vara med.")
    return add_player(state, name, selfie, persona)


def start(state: State, rng: random.Random) -> State:
    """The numbers follow arrival. The turn order does not: it is shuffled here."""
    require(state["phase"] == LOBBY, "Spelet har redan börjat.")
    require(
        len(state["players"]) >= MIN_PLAYERS_TO_START,
        f"Det behövs minst {MIN_PLAYERS_TO_START} spelare för att starta.",
    )
    new = copy.deepcopy(state)
    in_arrival_order = sorted(new["players"].values(), key=lambda p: p["number"])
    for number, player in enumerate(in_arrival_order, start=1):
        player["number"] = number  # closes gaps left by players removed in the lobby
    new["next_number"] = len(in_arrival_order) + 1
    new["line"] = [player["id"] for player in in_arrival_order]
    rng.shuffle(new["line"])
    new["gift_names"] = gift_names.shuffled(rng)
    new["phase"] = PICKING
    return new


def unwrap_gift(state: State, player_id: str, photo: str) -> State:
    """Rule 2. The gift exists from the moment its photo is uploaded."""
    player_in(state, player_id)
    require(game_is_in_play(state), "Spelet är inte igång.")
    require(not a_steal_is_running(state), "Turerna pausas medan en stöld pågår. Ta en pepparkaka så länge.")
    require(is_players_turn(state, player_id), "Det är inte din tur. Tålamod är också en julklapp.")
    require(bool(photo), "Ta ett foto av paketet.")
    new = copy.deepcopy(state)
    number = next_free_gift_number(new)
    new["gifts"][str(number)] = {"number": number, "photo": photo, "holder": player_id, "times_stolen": 0}
    new["players"][player_id]["gift"] = number
    new["line"].remove(player_id)
    _call_last_call_when_every_gift_is_out(new)
    return new


def start_steal(
    state: State,
    stealer_id: str,
    gift_number: int,
    rng: random.Random,
    now: float,
) -> State:
    """Rule 3. The attempt is spent here, whatever the duel brings. The defender picks the duel next."""
    stealer = player_in(state, stealer_id)
    require(game_is_in_play(state), "Det går inte att stjäla just nu.")
    require(not a_steal_is_running(state), "En annan stöld pågår. En i taget, det här är ingen auktion.")
    require(not quick.is_open(state), "En snabbfråga pågår. Svara på den först, stjäl sedan.")
    require(has_steal_attempt_left(stealer), "Du har inga stöldförsök kvar. Girighet har sina gränser.")
    gift = gift_in(state, gift_number)
    require(gift["holder"] != stealer_id, "Du har redan det paketet. Att stjäla från sig själv är ett nytt bottenrekord.")
    times_before_it_locks = settings.of(state)["steals_before_a_gift_locks"]
    require(not gift_is_locked(state, gift), f"Det paketet har stulits {times_before_it_locks} gånger och är låst. Låt det vila i frid.")
    require(not gift_is_frozen(gift), "Det paketet är fryst. Försök igen när det har tinat.")

    new = copy.deepcopy(state)
    new["players"][stealer_id]["steal_attempts_left"] -= 1
    animation = rng.choice(sorted(TAKEOVER_SECONDS))
    new["steal"] = {
        "id": new["next_steal_id"],
        "stealer": stealer_id,
        "owner": gift["holder"],
        "gift": gift_number,
        "animation": animation,
        "takeover_ends_at": now + TAKEOVER_SECONDS[animation] + TAKEOVER_FADE_OUT_SECONDS,
        "duel": duel.not_yet_chosen(),
    }
    new["next_steal_id"] += 1
    return new


def resolve_steal(state: State) -> State:
    """Rules 5 and 6. Applies the finished duel and lets the turns run again."""
    require(a_steal_is_running(state), "Ingen stöld pågår.")
    require(duel.duel_is_finished(state["steal"]), "Duellen är inte slut än.")
    new = copy.deepcopy(state)
    steal = new["steal"]
    stealer_won = steal["duel"]["winner"] == steal["stealer"]
    if stealer_won:
        hand_gift_over(new, steal["gift"], steal["stealer"])
        stolen_gift = new["gifts"][str(steal["gift"])]
        stolen_gift["times_stolen"] = stolen_gift.get("times_stolen", 0) + 1
    settled = _log_settled_steal(new, steal, stealer_won=stealer_won, shielded=False)
    new["last_steal"] = {
        "id": steal["id"],
        "stealer": steal["stealer"],
        "owner": steal["owner"],
        "gift": steal["gift"],
        "stealer_won": stealer_won,
        "revenge": settled["revenge"],
    }
    new["steal"] = None
    _thaw_one_steal(new)
    _end_when_nobody_can_steal(new)
    return new


def bounce_steal(state: State) -> State:
    """The Sköld power: the steal ends before its duel. Nothing moves, and the stealer's attempt stays spent."""
    require(a_steal_is_running(state), "Ingen stöld pågår.")
    new = copy.deepcopy(state)
    steal = new["steal"]
    new["last_steal"] = {
        "id": steal["id"],
        "stealer": steal["stealer"],
        "owner": steal["owner"],
        "gift": steal["gift"],
        "stealer_won": False,
        "shielded": True,
    }
    _log_settled_steal(new, steal, stealer_won=False, shielded=True)
    new["steal"] = None
    _thaw_one_steal(new)
    _end_when_nobody_can_steal(new)
    return new


def took_it_from_them_earlier(log: list[dict[str, Any]], gift_number: int, taker_id: str, from_id: str) -> bool:
    return any(
        earlier["gift"] == gift_number and earlier["stealer_won"] and earlier["stealer"] == taker_id and earlier["owner"] == from_id
        for earlier in log
    )


def _log_settled_steal(state: State, steal: dict[str, Any], *, stealer_won: bool, shielded: bool) -> dict[str, Any]:
    """Changes the state in place. Revenge: the stealer wins back a gift this owner once stole from them."""
    log = state.setdefault("log", [])
    played = steal["duel"]
    is_revenge = stealer_won and took_it_from_them_earlier(log, steal["gift"], steal["owner"], steal["stealer"])
    settled = {
        "steal": steal["id"],
        "stealer": steal["stealer"],
        "owner": steal["owner"],
        "gift": steal["gift"],
        "stealer_won": stealer_won,
        "shielded": shielded,
        "category": duel.category_of(played) if played.get("kind") else None,
        "revenge": is_revenge,
        "stage_votes": dict(played.get("votes", {})) if played.get("kind") == duel.STAGE else {},
        "fastest_reaction": _fastest_reactions(played),
        "room_right": _room_right(played),
        "bets": {} if shielded else bets.bets_that_count(steal),
    }
    log.append(settled)
    return settled


def _room_right(played: dict[str, Any]) -> dict[str, int]:
    """How many rounds each player in the room got right while watching the duel."""
    rounds_played = [*played.get("closed_rounds", []), *([played["round"]] if played.get("round") else [])]
    right: dict[str, int] = {}
    for each_round in rounds_played:
        for player_id in rounds.room_scorers(each_round, played["kind"]):
            right[player_id] = right.get(player_id, 0) + 1
    return right


def _fastest_reactions(played: dict[str, Any]) -> dict[str, float]:
    """Each duelist's best real reaction in a reaction duel; false starts do not count."""
    if played.get("kind") != duel.REACTION:
        return {}
    rounds_played = [*played.get("closed_rounds", []), *([played["round"]] if played.get("round") else [])]
    fastest: dict[str, float] = {}
    for each_round in rounds_played:
        for player_id, given in each_round.get("answers", {}).items():
            reaction_ms = given["value"]
            is_a_real_reaction = reaction_ms is not None and reaction_ms >= 100
            if is_a_real_reaction and reaction_ms < fastest.get(player_id, float("inf")):
                fastest[player_id] = reaction_ms
    return fastest


def _thaw_one_steal(state: State) -> None:
    for gift in state["gifts"].values():
        if gift_is_frozen(gift):
            gift["frozen_for_steals"] -= 1


def stop_stealing(state: State, player_id: str) -> State:
    """During last call a player says they are done. The game ends once everyone is."""
    player = player_in(state, player_id)
    require(state["phase"] == LAST_CALL, "Vänta tills alla paket är öppnade. Sedan kan du säga att du är klar.")
    stealing_now = a_steal_is_running(state) and state["steal"]["stealer"] == player_id
    require(not stealing_now, "Gör klart din stöld först.")
    require(has_steal_attempt_left(player), "Du är redan klar. Luta dig tillbaka och titta på de andra.")
    new = copy.deepcopy(state)
    new["players"][player_id]["steal_attempts_left"] = 0
    new["players"][player_id]["said_done"] = True
    new["last_done"] = {"id": (state.get("last_done") or {}).get("id", 0) + 1, "player": player_id}  # for the others' screens
    _end_when_nobody_can_steal(new)
    return new


def _call_last_call_when_every_gift_is_out(state: State) -> None:
    """Changes the state in place. With no host, last call comes by itself."""
    last_gift_was_unwrapped = state["phase"] == PICKING and every_gift_is_unwrapped(state)
    if last_gift_was_unwrapped:
        state["phase"] = LAST_CALL
        _end_when_nobody_can_steal(state)


def _end_when_nobody_can_steal(state: State) -> None:
    game_is_over = (
        state["phase"] == LAST_CALL and not a_steal_is_running(state) and nobody_can_steal_any_more(state)
    )
    if game_is_over:
        state["phase"] = ENDED


def last_call(state: State) -> State:
    require(state["phase"] == PICKING, "Sista chansen kommer efter att alla har öppnat sina paket.")
    require(every_gift_is_unwrapped(state), "Någon har fortfarande ett paket att öppna.")
    require(not a_steal_is_running(state), "En stöld pågår.")
    new = copy.deepcopy(state)
    new["phase"] = LAST_CALL
    return new


def end(state: State) -> State:
    require(state["phase"] == LAST_CALL, "Ge en sista chans att stjäla först.")
    require(not a_steal_is_running(state), "En stöld pågår.")
    new = copy.deepcopy(state)
    new["phase"] = ENDED
    return new
