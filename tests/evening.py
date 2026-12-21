"""A whole evening, played by six bots on a server of their own, with empty data and the real question banks.

It stands in for the rehearsal with six people that could not be held before the 22nd. Every move goes through
the phones' own routes, as the phones send it; the admin page is never used. The settings are changed before the
start, every gift is unwrapped, and the bots steal, duel, bet, use their superpowers, answer the snabbfrågor and
say they are done in last call, until the game ends on its own. The clock is the test's: time passes only when
the bots let it, and the referee then makes the moves that are due, as the real one does.

After every move the rules are checked: the line, the gifts, the steals left, the locks and the frost, the
clock, and that nothing secret reaches the big screen or another player's phone. At the end the style points on
the end screen must add up to what the bots counted themselves. Each seed is a different evening.

The bots are not fair players. They read the answers from the state, so the evening can decide who wins a round:
whoever holds Revansch plays badly until they have used it, so that they lose a duel and can ask for a rematch.

Used by `tests/test_whole_evening.py`, and by `screen_tour.py`, which stops the same evening at a named moment so
the pages can be looked at.
"""

from __future__ import annotations

import base64
import json
import random
import struct
import threading
import urllib.error
import urllib.request
import zlib
from collections import Counter
from pathlib import Path

import server
from game import duel, personas, powers, public_view, quick, rounds, rules, settings, tasks
from game import live as live_game
from tests.helpers import assert_line_is_consistent

MOST_MOVES_IN_AN_EVENING = 4000

CHANGED_SETTINGS = {
    "steal_attempts": 3,
    "steals_before_a_gift_locks": 3,
    "duel_answer_seconds": settings.LIMITS["duel_answer_seconds"][0],
    "quick_answer_seconds": settings.LIMITS["quick_answer_seconds"][0],
}

PEOPLE = [  # made up: the real personas are about real people and stay out of the repository
    {"id": "anna", "name": "Anna", "cant_pick": ["maths"], "figure": "tomten"},
    {"id": "bo", "name": "Bo", "cant_pick": ["reaction"], "figure": "pepparkakan"},
    {"id": "cecilia", "name": "Cecilia", "cant_pick": ["trivia"], "figure": "snogubben"},
    {"id": "david", "name": "David", "cant_pick": [], "figure": "rudolf"},
    {"id": "ebba", "name": "Ebba", "cant_pick": ["nintendo"], "figure": "pingvinen"},
    {"id": "maximilian", "name": "Maximilian", "cant_pick": ["makeup_and_series"], "figure": "nissen"},  # the long name
]
FAMILY_QUESTIONS = [
    {"id": f"q-{person['id']}", "question": f"Vem av oss heter {person['name']}?", "answer": person["id"]}
    for person in PEOPLE
] + [{"id": "q-nobody", "question": "Vem av oss har varit på månen?", "answer": personas.NOBODY}]

ALL_DUEL_KINDS = {duel.QUIZ, duel.GUESSTIMATE, duel.REACTION, duel.ROCK_PAPER_SCISSORS, duel.FIFTY_FIFTY, duel.STAGE}
MULTIPLE_CHOICE_SUBJECTS = (duel.TRIVIA, duel.NINTENDO, duel.MAKEUP_AND_SERIES, duel.ABOUT_US)
USED_BETWEEN_STEALS = (powers.FREEZE, powers.SHUFFLE, powers.SWAP)

# The moments screen_tour.py can stop at. A duel's moment is "duell-" and its category, a power's "kraft-" and its kind.
STOPS = (
    ["lobby", "paketoppning", "stold", "val-av-duell"]
    + [f"duell-{category}" for category in duel.CATEGORIES]
    + ["rond-avgjord", "duell-avgjord"]
    + [f"kraft-{kind}" for kind in powers.POWERS]
    + ["snabbfraga", "snabbfraga-svar", "sista-chansen", "slutet"]
)


class Stopped(Exception):
    """The evening reached the moment it was asked to stop at."""


def gift_photo(number: int) -> str:
    """A small real picture of a wrapped gift, a different colour for each, as a phone would send it."""
    width = height = 96
    paper = [(200, 40, 50), (30, 110, 70), (40, 70, 160), (210, 160, 30), (120, 50, 140), (20, 130, 140)][number % 6]
    ribbon = (245, 235, 215)
    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            on_the_ribbon = abs(x - width // 2) < 7 or abs(y - height // 2) < 7
            row += bytes(ribbon if on_the_ribbon else paper)
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode()


class Clock:
    def __init__(self, start: float) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


# The style points as they were decided, written out here so that a changed number in game/awards.py is noticed.
POINTS = {
    "stolen": 2, "defended": 2, "revenge": 3, "shielded": 1, "stage_vote": 1, "quick": 1, "hattrick": 3,
    "right_bet": 1, "room_right": 1, "quick_right": 1, "quick_first": 1,
}
REACTION_FOR_A_POINT_MS = 250
WINS_IN_A_ROW_FOR_A_HATTRICK = 3


class Scorekeeper:
    """The style points as the bots saw them earned, counted apart from the game, so the end screen can be checked."""

    def __init__(self) -> None:
        self.points: Counter[str] = Counter()
        self.in_a_row: Counter[str] = Counter()
        self.won_from: set[tuple[int, str, str]] = set()  # (gift, taker, from) for every won steal

    def shielded(self, owner: str) -> None:
        self.points[owner] += POINTS["shielded"]

    def duel_settled(self, steal: dict) -> None:
        stealer, owner, played = steal["stealer"], steal["owner"], steal["duel"]
        winner = played["winner"]
        loser = owner if winner == stealer else stealer
        self.points[winner] += POINTS["stolen"] if winner == stealer else POINTS["defended"]
        if winner == stealer:
            if (steal["gift"], owner, stealer) in self.won_from:
                self.points[stealer] += POINTS["revenge"]
            self.won_from.add((steal["gift"], stealer, owner))
        if played["kind"] == duel.STAGE:
            for chosen in played["votes"].values():
                self.points[chosen] += POINTS["stage_vote"]
        else:
            self._rounds_settled(played, steal)
        self.in_a_row[winner] += 1
        self.in_a_row[loser] = 0
        if self.in_a_row[winner] == WINS_IN_A_ROW_FOR_A_HATTRICK:
            self.points[winner] += POINTS["hattrick"]

    def _rounds_settled(self, played: dict, steal: dict) -> None:
        every_round = [*played["closed_rounds"], *([played["round"]] if played["round"] else [])]
        if played["kind"] not in duel.VOTED_ON_BY_THE_ROOM:
            for bettor, backed in steal.get("bets", {}).items():
                if backed == played["winner"]:
                    self.points[bettor] += POINTS["right_bet"]
        best_reaction: dict[str, float] = {}
        for each in every_round:
            if played["kind"] == duel.REACTION:
                for player, given in each["answers"].items():
                    is_real = given["value"] is not None and given["value"] >= rounds.FASTEST_HUMAN_REACTION_MS
                    if is_real:
                        best_reaction[player] = min(given["value"], best_reaction.get(player, float("inf")))
            counts = each.get("counted", True) and each["answer"] is not None and each.get("crowd")
            if counts and played["kind"] == duel.QUIZ:
                for player, given in each["crowd"].items():
                    if rounds.is_the_right_answer(given["value"], each["answer"]):
                        self.points[player] += POINTS["room_right"]
            elif counts and played["kind"] == duel.GUESSTIMATE:
                off_by = {player: abs(given["value"] - each["answer"]) for player, given in each["crowd"].items()}
                for player, distance in off_by.items():
                    if distance == min(off_by.values()):
                        self.points[player] += POINTS["room_right"]
        for player, reaction_ms in best_reaction.items():
            if reaction_ms < REACTION_FOR_A_POINT_MS:
                self.points[player] += POINTS["quick"]

    def quick_question(self, right: list[str], first: str | None) -> None:
        for player in right:
            self.points[player] += POINTS["quick_right"]
        if first is not None:
            self.points[first] += POINTS["quick_first"]


class Evening:
    """A server with an empty data folder, six phones, and the bots that play on them."""

    def __init__(self, data_folder: Path, seed: int, *, port: int = 0, stop_at: str | None = None, clock_starts_at: float = 10_000.0) -> None:
        assert stop_at is None or stop_at in STOPS, f"no stop called {stop_at}"
        self.rng = random.Random(seed)
        self.clock = Clock(clock_starts_at)
        self.data_folder = data_folder
        self.banks = self._banks(data_folder.parent)
        self.live = live_game.LiveGame(
            self.banks, self.data_folder / "photos", data_folder=self.data_folder,
            clock=self.clock, rng=random.Random(seed * 1000),
        )
        self.server = server.make_server(self.live, "unused-host-key", address="127.0.0.1", port=port)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.stop_at = stop_at
        self.tokens: dict[str, str] = {}
        self.moves = 0
        self.kinds_played: set[str] = set()
        self.powers_used: set[str] = set()
        self.undealt_power: str | None = None
        self.bets_taken_on: set[int] = set()
        self.shield_kept_for_later: set[int] = set()
        self.refusals_checked: set[str] = set()
        self.saw_last_call = False
        self.someone_said_done = False
        self.score = Scorekeeper()

    def _banks(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        personas_file = folder / "personas-for-the-bots.json"
        personas_file.write_text(json.dumps({"personas": PEOPLE, "about_us": FAMILY_QUESTIONS}), encoding="utf-8")
        return personas.add_to_banks(tasks.load_banks(), personas.load(personas_file))

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    # --- talking to the server, as a phone does ----------------------------------

    def request(self, method, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")

    def move(self, player_id, route, **body):
        """A move the bot believes is allowed. A refusal fails the evening with the rule's own words."""
        status, answer = self.request("POST", f"/api/{route}", body, {"X-Token": self.tokens[player_id]})
        assert status == 200, f"{self.name(player_id)} {route} {body}: {answer}"
        self.moves += 1
        if route == "power":
            self._note_power_used(player_id, body["kind"])
        self.check_everything()
        if route == "power":
            self.stop_if(f"kraft-{body['kind']}")

    def refused(self, player_id, route, words, **body):
        status, answer = self.request("POST", f"/api/{route}", body, {"X-Token": self.tokens[player_id]})
        assert status == 400 and words in answer["error"], f"{route} {body} should be refused: {status} {answer}"

    def screen_view(self):
        """What the big screen is sent first on its stream."""
        with urllib.request.urlopen(self.base + "/events", timeout=5) as stream:
            while True:
                line = stream.readline().decode()
                if line.startswith("data:"):
                    return json.loads(line.removeprefix("data:"))

    def pass_time(self, seconds):
        """The referee looks before and after, as the real one does five times a second."""
        self.live.tick()
        self.clock.now += seconds
        for _ in range(4):
            self.live.tick()
        self.check_everything()

    @property
    def state(self):
        return self.live.state

    def name(self, player_id):
        return self.state["players"][player_id]["name"]

    def players(self):
        return list(self.state["players"])

    def settings(self):
        return settings.of(self.state)

    def holds(self, player_id, kind):
        return powers.holds_unused(self.state["players"][player_id], kind)

    def _note_power_used(self, player_id, kind):
        """Six players, seven powers: the deal leaves one out. The first to use theirs is handed it, so every
        power is played every evening. That is the one place the evening changes the state behind the rules."""
        self.powers_used.add(kind)
        if self.undealt_power is not None:
            with self.live.lock:
                self.live.state["players"][player_id]["power"] = {"kind": self.undealt_power, "used": False}
            self.undealt_power = None

    # --- stopping for the screen tour ----------------------------------------------

    def stop_if(self, moment):
        if moment == self.stop_at:
            raise Stopped(moment)

    def stop_at_the_moment_it_is(self):
        """Names what the screens show now, and stops there if that is the moment asked for."""
        if self.stop_at is None:
            return
        state, steal, now = self.state, self.state["steal"], self.clock.now
        asked = state.get("quick")
        if state["phase"] == rules.ENDED:
            self.stop_if("slutet")
        elif quick.is_open(state) and not asked["answers"]:
            self.stop_if("snabbfraga")
        elif asked and not asked["is_open"] and asked.get("shown_until", 0) > now and steal is None:
            self.stop_if("snabbfraga-svar")
        if steal is None:
            if state["phase"] == rules.LAST_CALL and not quick.is_open(state):
                self.stop_if("sista-chansen")
            elif state["phase"] == rules.PICKING and state["gifts"] and state["line"] and not quick.is_open(state):
                self.stop_if("paketoppning")
            return
        played = steal["duel"]
        if played["status"] == duel.CHOOSING:
            self.stop_if("val-av-duell" if duel.takeover_has_ended(steal, now) else "stold")
        elif played["status"] == duel.FINISHED:
            self.stop_if("duell-avgjord")
        elif played["kind"] == duel.STAGE and not played["votes"]:
            self.stop_if("duell-stage")
        elif played["kind"] != duel.STAGE and played["round"]["is_open"]:
            nothing_given_yet = not (played["round"]["answers"] or played["round"]["votes"] or played["round"]["crowd"])
            if nothing_given_yet:
                self.stop_if(f"duell-{duel.category_of(played)}")
        elif played["kind"] != duel.STAGE:
            self.stop_if("rond-avgjord")

    # --- the evening --------------------------------------------------------------

    def play(self):
        self.set_up()
        while self.state["phase"] != rules.ENDED:
            assert self.moves < MOST_MOVES_IN_AN_EVENING, "the evening never ended"
            self.play_one_step()

    def set_up(self):
        states_folder = self.data_folder / "states"
        assert len(list(states_folder.iterdir())) == 1, "the data folder was not empty"  # just the new game
        for person in PEOPLE:
            status, answer = self.request(
                "POST", "/api/join", {"name": "vad som helst", "persona": person["id"], "figure": person["figure"]}
            )
            assert status == 200, answer
            self.tokens[self.live.player_for(answer["token"])] = answer["token"]
        status, answer = self.request("POST", "/api/settings", CHANGED_SETTINGS)
        assert status == 200, answer
        assert self.screen_view()["settings"] == CHANGED_SETTINGS
        assert all(player["steal_attempts_left"] == 3 for player in self.state["players"].values())
        self.stop_if("lobby")

        self.move(self.rng.choice(self.players()), "start")
        status, answer = self.request("POST", "/api/settings", {"steal_attempts": 1})
        assert status == 400 and "innan spelet har börjat" in answer["error"]
        dealt = [player["power"]["kind"] for player in self.state["players"].values()]
        assert len(set(dealt)) == 6
        (self.undealt_power,) = set(powers.POWERS) - set(dealt)

    def play_one_step(self):
        if quick.is_open(self.state):
            self.answer_the_quick_question()
        elif self.state["steal"] is not None:
            self.play_the_steal(self.state["steal"])
        elif quick.is_due(self.state):
            self.pass_time(self.live.quick_pause)  # the room sees where the gift went, then the question comes
        else:
            self.between_steals()

    # --- between steals ----------------------------------------------------------

    def between_steals(self):
        self.saw_last_call |= self.state["phase"] == rules.LAST_CALL
        if self.use_a_power_between_steals():
            return
        self.check_a_refusal_now_and_then()
        stealers = [player for player in self.players() if self.gifts_they_could_steal(player)]
        up = rules.who_is_up(self.state)
        if self.state["phase"] == rules.PICKING:
            keep_one_for_last_call = [p for p in stealers if self.state["players"][p]["steal_attempts_left"] > 1]
            someone_steals = keep_one_for_last_call and (up is None or self.rng.random() < 0.35)
            if someone_steals:
                self.start_a_steal(keep_one_for_last_call)
            elif up is None:
                self.start_a_steal(stealers)
            else:
                self.move(up, "unwrap", photo=gift_photo(len(self.state["gifts"]) + 1))
            return
        done_without_a_choice = [
            player for player in self.players()
            if self.state["players"][player]["steal_attempts_left"] and player not in stealers
        ]
        first_to_say_done = not self.someone_said_done and len(stealers) >= 2
        if done_without_a_choice:
            self.say_done(done_without_a_choice[0])
        elif first_to_say_done or self.rng.random() < 0.15:
            self.say_done(self.rng.choice(self.without_a_power_waiting(stealers)))
        else:
            self.start_a_steal(stealers)

    def without_a_power_waiting(self, players):
        """Whoever still has a duel power to play keeps stealing, if anyone else can say done instead."""
        duel_powers = (powers.CHALLENGERS_PICK, powers.CHEAT_SHEET, powers.REMATCH)
        free = [player for player in players if not any(self.holds(player, kind) for kind in duel_powers)]
        return free or players

    def say_done(self, player_id):
        self.move(player_id, "done_stealing")
        self.someone_said_done = True

    def gifts_they_could_steal(self, player_id):
        if not self.state["players"][player_id]["steal_attempts_left"]:
            return []
        return [
            gift for gift in self.state["gifts"].values()
            if gift["holder"] != player_id and not rules.gift_is_locked(self.state, gift) and not rules.gift_is_frozen(gift)
        ]

    def start_a_steal(self, stealers):
        """The bots steal so that the powers get their chance: Utmanarens val, Fusklappen and Revansch need their
        holder in a duel, and Skölden needs its holder to be stolen from."""
        duel_powers = (powers.CHALLENGERS_PICK, powers.CHEAT_SHEET, powers.REMATCH)
        waiting_for_a_duel = [player for player in stealers if any(self.holds(player, kind) for kind in duel_powers)]
        stealer = self.rng.choice(waiting_for_a_duel if waiting_for_a_duel and self.rng.random() < 0.7 else stealers)
        gifts = self.gifts_they_could_steal(stealer)
        shielded = [gift for gift in gifts if self.holds(gift["holder"], powers.SHIELD)]
        defenders_with_a_duel_power = [
            gift for gift in gifts if any(self.holds(gift["holder"], kind) for kind in (powers.CHEAT_SHEET, powers.REMATCH))
        ]
        nearly_locked = [gift for gift in gifts if gift["times_stolen"] == self.settings()["steals_before_a_gift_locks"] - 1]
        if shielded and self.rng.random() < 0.7:
            gift = self.rng.choice(shielded)
        elif defenders_with_a_duel_power and self.rng.random() < 0.5:
            gift = self.rng.choice(defenders_with_a_duel_power)
        elif nearly_locked and self.rng.random() < 0.6:
            gift = self.rng.choice(nearly_locked)
        else:
            gift = self.rng.choice(gifts)
        attempts_before = self.state["players"][stealer]["steal_attempts_left"]
        self.move(stealer, "steal", gift=gift["number"])
        assert self.state["players"][stealer]["steal_attempts_left"] == attempts_before - 1, "the steal was not counted"

    def use_a_power_between_steals(self):
        in_last_call = self.state["phase"] == rules.LAST_CALL
        for player in self.players():
            for kind in USED_BETWEEN_STEALS:
                wants_to = in_last_call or self.rng.random() < 0.25
                if self.holds(player, kind) and wants_to and self.use_between_steals(player, kind):
                    return True
        return False

    def use_between_steals(self, player_id, kind):
        movable = [gift for gift in self.state["gifts"].values() if powers.can_be_moved(self.state, gift)]
        if kind == powers.FREEZE:
            freezable = [gift for gift in self.state["gifts"].values() if not rules.gift_is_locked(self.state, gift)]
            if not freezable:
                return False
            gift = self.rng.choice(freezable)
            self.move(player_id, "power", kind=kind, gift=gift["number"])
            assert self.state["gifts"][str(gift["number"])]["frozen_for_steals"] == powers.FROZEN_FOR_STEALS
            return True
        if kind == powers.SHUFFLE:
            if len(movable) < 2:
                return False
            before = {gift["number"]: gift["holder"] for gift in self.state["gifts"].values()}
            self.move(player_id, "power", kind=kind)
            for gift in self.state["gifts"].values():
                if not powers.can_be_moved(self.state, gift):
                    assert gift["holder"] == before[gift["number"]], "Julkaos moved a locked or frozen gift"
            return True
        others = [gift["holder"] for gift in movable if gift["holder"] != player_id]
        if len(others) < 2:
            return False
        first, second = self.rng.sample(others, 2)
        gifts_before = (self.state["players"][first]["gift"], self.state["players"][second]["gift"])
        self.move(player_id, "power", kind=kind, players=[first, second])
        assert (self.state["players"][second]["gift"], self.state["players"][first]["gift"]) == gifts_before
        return True

    def check_a_refusal_now_and_then(self):
        """The rules say no to the moves the phones should never offer, in their own words."""
        locked = [gift for gift in self.state["gifts"].values() if rules.gift_is_locked(self.state, gift)]
        frozen = [gift for gift in self.state["gifts"].values() if rules.gift_is_frozen(gift)]
        for why, gifts, words in (("locked", locked, "låst"), ("frozen", frozen, "fryst")):
            someone_could_try = [
                (player, gift) for gift in gifts for player in self.players()
                if self.state["players"][player]["steal_attempts_left"] and gift["holder"] != player
            ]
            if someone_could_try and why not in self.refusals_checked:
                player, gift = someone_could_try[0]
                self.refused(player, "steal", words, gift=gift["number"])
                self.refusals_checked.add(why)

    # --- the snabbfråga -------------------------------------------------------------

    def answer_the_quick_question(self):
        asked = self.state["quick"]
        assert asked["answer_by"] - self.clock.now == self.settings()["quick_answer_seconds"]
        sleeping, right_in_order = [], []
        for player in self.rng.sample(self.players(), len(self.players())):
            if self.rng.random() < 0.1:
                sleeping.append(player)
                continue
            value = asked["answer"] if self.rng.random() < 0.5 else self.rng.choice(asked["options"])
            if value == asked["answer"]:
                right_in_order.append(player)
            self.move(player, "quick_answer", value=value)
        if sleeping:
            self.pass_time(asked["answer_by"] - self.clock.now - 0.5)
            assert quick.is_open(self.state), "the snabbfråga closed before its time was up"
            self.pass_time(0.5)
        assert not quick.is_open(self.state), "the snabbfråga stayed open after its time"
        closed = self.state["quick"]
        assert closed["right"] == sorted(right_in_order)
        self.score.quick_question(right_in_order, right_in_order[0] if right_in_order else None)

    # --- the steal and its duel --------------------------------------------------------

    def play_the_steal(self, steal):
        status = steal["duel"]["status"]
        if status == duel.CHOOSING:
            self.before_the_duel(steal)
        elif status == duel.RUNNING and steal["duel"]["kind"] == duel.STAGE:
            self.vote(steal, "the stage")
        elif status == duel.RUNNING:
            self.play_a_round(steal)
        else:
            self.after_the_duel(steal)

    def before_the_duel(self, steal):
        stealer, owner = steal["stealer"], steal["owner"]
        shield_is_kept_this_time = steal["id"] in self.shield_kept_for_later
        if self.holds(stealer, powers.CHALLENGERS_PICK) and "picker" not in steal:
            self.move(stealer, "power", kind=powers.CHALLENGERS_PICK)
            return
        if self.holds(owner, powers.SHIELD) and not shield_is_kept_this_time:
            keeps_it_for_later = "shield-late" not in self.refusals_checked and self.rng.random() < 0.5
            if keeps_it_for_later:
                self.shield_kept_for_later.add(steal["id"])  # and tries it once the duel has begun
                return
            self.move(owner, "power", kind=powers.SHIELD)
            assert self.state["steal"] is None and self.state["last_steal"]["shielded"]
            assert self.state["players"][owner]["gift"] == steal["gift"]
            self.score.shielded(owner)
            return
        if steal["id"] not in self.bets_taken_on:
            self.bets_taken_on.add(steal["id"])
            for watcher in self.players():
                if not duel.is_duelist(steal, watcher) and self.rng.random() < 0.6:
                    self.move(watcher, "bet", **{"for": self.rng.choice([stealer, owner])})
            return
        left_of_the_takeover = steal["takeover_ends_at"] - self.clock.now
        if left_of_the_takeover > 0:
            self.pass_time(left_of_the_takeover)
            return
        picker = steal.get("picker", owner)
        self.move(picker, "pick_duel", category=self.category_for(picker, steal))
        self.kinds_played.add(self.state["steal"]["duel"]["kind"])
        if shield_is_kept_this_time and self.holds(owner, powers.SHIELD):
            self.refused(owner, "power", "Duellen har redan börjat", kind=powers.SHIELD)
            self.refusals_checked.add("shield-late")

    def category_for(self, picker, steal):
        """The duel a screen tour stops at, if it may; else a quiz with options when a duelist has a Fusklapp to
        use; else the least played kind of duel, so every evening has them all."""
        allowed = [category for category in duel.CATEGORIES if category not in self.state["players"][picker]["persona"]["cant_pick"]]
        wanted_by_the_tour = (self.stop_at or "").removeprefix("duell-")
        if wanted_by_the_tour in allowed:
            return wanted_by_the_tour
        someone_has_a_cheat_sheet = any(self.holds(duelist, powers.CHEAT_SHEET) for duelist in (steal["stealer"], steal["owner"]))
        with_options = [category for category in allowed if category in MULTIPLE_CHOICE_SUBJECTS]
        if someone_has_a_cheat_sheet and with_options:
            return self.rng.choice(with_options)
        not_played_yet = [category for category in allowed if self.kind_of(category) not in self.kinds_played]
        return self.rng.choice(not_played_yet or allowed)

    @staticmethod
    def kind_of(category):
        return duel.QUIZ if category in duel.QUIZ_SUBJECTS else category

    def vote(self, steal, what):
        voters = rounds.voters(self.state, steal)
        stays_quiet = self.rng.choice(voters) if self.rng.random() < 0.3 else None
        duelists = [steal["stealer"], steal["owner"]]
        deserving = [duelist for duelist in duelists if not self.wants_a_rematch_later(duelist)] or duelists
        for voter in voters:
            if voter != stays_quiet:
                self.move(voter, "vote", **{"for": self.rng.choice(deserving)})
        if self._vote_is_still_open():
            self.move(self.rng.choice(self.players()), "count_votes")  # one phone is in a pocket
        assert not self._vote_is_still_open(), what

    def _vote_is_still_open(self):
        steal = self.state["steal"]
        if steal["duel"]["kind"] == duel.STAGE:
            return steal["duel"]["status"] == duel.RUNNING
        return steal["duel"]["round"]["is_open"]

    def play_a_round(self, steal):
        current = steal["duel"]["round"]
        if not current["is_open"]:
            self.on_to_the_next_round(steal)
        elif steal["duel"]["kind"] == duel.FIFTY_FIFTY:
            self.vote(steal, "the 50/50 round")
        else:
            self.answer_on_the_phones(steal)

    def on_to_the_next_round(self, steal):
        if rounds.count_up_is_running(steal, self.clock.now):
            self.pass_time(steal["duel"]["round"]["count_up"]["ends_at"] - self.clock.now)
            return
        self.move(self.rng.choice(self.players()), "next_round")

    def answer_on_the_phones(self, steal):
        kind = steal["duel"]["kind"]
        stealer, owner = steal["stealer"], steal["owner"]
        assert steal["duel"]["round"]["answer_by"] - self.clock.now == self.settings()["duel_answer_seconds"]
        for duelist in (stealer, owner):
            has_options = bool(steal["duel"]["round"].get("options"))
            if self.holds(duelist, powers.CHEAT_SHEET) and has_options:
                self.move(duelist, "power", kind=powers.CHEAT_SHEET)
                struck = self.state["steal"]["duel"]["round"]["struck_out"][duelist]
                assert len(struck) == 2 and self.state["steal"]["duel"]["round"]["answer"] not in struck
        if kind in rounds.ANSWERED_BY_THE_ROOM_TOO:
            for watcher in self.players():
                if not duel.is_duelist(steal, watcher) and self.rng.random() < 0.5:
                    self.move(watcher, "answer", value=self.an_answer(watcher, plays_well=self.rng.random() < 0.5))
        sleepy = self.rng.choice([stealer, owner]) if self.rng.random() < 0.08 else None
        order = self.rng.sample([stealer, owner], 2)
        loses_on_purpose = [d for d in order if self.wants_a_rematch_later(d)]
        order.sort(key=lambda d: d in loses_on_purpose)  # the bad player answers last, to lose rock-paper-scissors
        for duelist in order:
            if duelist == sleepy:
                continue
            self.clock.now += self.rng.uniform(0.5, 3)
            plays_well = duelist not in loses_on_purpose and self.rng.random() < 0.6
            passes = kind == duel.QUIZ and not plays_well and self.rng.random() < 0.15
            if passes:
                self.move(duelist, "answer", value=None, **{"pass": True})
            else:
                self.move(duelist, "answer", value=self.an_answer(duelist, plays_well=plays_well, against=order[0]))
        if sleepy is not None:
            answer_by = self.state["steal"]["duel"]["round"]["answer_by"]
            self.pass_time(answer_by - self.clock.now - 0.5)
            assert self.state["steal"]["duel"]["round"]["is_open"], "the round closed before its time was up"
            self.pass_time(0.5)
        assert not self.state["steal"]["duel"]["round"]["is_open"], "the round stayed open after its time"

    def wants_a_rematch_later(self, duelist):
        return self.holds(duelist, powers.REMATCH) and not self.state["steal"].get("rematched")

    def an_answer(self, player_id, *, plays_well, against=None):
        current = self.state["steal"]["duel"]["round"]
        kind = self.state["steal"]["duel"]["kind"]
        if kind == duel.QUIZ:
            struck = current.get("struck_out", {}).get(player_id, [])
            wrong = [option for option in (current.get("options") or []) if option != current["answer"] and option not in struck]
            return current["answer"] if plays_well or not wrong else self.rng.choice(wrong)
        if kind == duel.GUESSTIMATE:
            off_by = self.rng.uniform(0.9, 1.1) if plays_well else self.rng.uniform(2, 5)
            return round(current["answer"] * off_by)
        if kind == duel.REACTION:
            return self.rng.randint(150, 350) if plays_well else self.rng.choice([None, 40, 2000])
        their_pick = current["answers"].get(against, {}).get("value") if against != player_id else None
        can_lose_on_purpose = not plays_well and their_pick is not None
        if can_lose_on_purpose:
            return rounds.BEATS[their_pick]  # what their pick beats
        return self.rng.choice(list(rounds.BEATS))

    def after_the_duel(self, steal):
        loser = steal["owner"] if steal["duel"]["winner"] == steal["stealer"] else steal["stealer"]
        if self.holds(loser, powers.REMATCH) and not steal.get("rematched"):
            self.move(loser, "power", kind=powers.REMATCH)
            assert self.state["steal"]["duel"]["status"] == duel.RUNNING and self.state["steal"]["rematched"]
            return
        if rounds.count_up_is_running(steal, self.clock.now):
            self.pass_time(steal["duel"]["round"]["count_up"]["ends_at"] - self.clock.now)
        before = {gift["number"]: gift["holder"] for gift in self.state["gifts"].values()}
        self.pass_time(self.live.result_pause)
        assert self.state["steal"] is None, "the gifts should have moved once the result had been shown"
        self.check_the_steal_was_settled(steal, before)
        self.score.duel_settled(steal)

    def check_the_steal_was_settled(self, steal, before):
        stealer_won = steal["duel"]["winner"] == steal["stealer"]
        holder_now = self.state["gifts"][str(steal["gift"])]["holder"]
        assert holder_now == (steal["stealer"] if stealer_won else before[steal["gift"]])
        assert self.state["log"][-1]["steal"] == steal["id"] and self.state["log"][-1]["stealer_won"] == stealer_won

    # --- the rules, after every move ------------------------------------------------------

    def check_everything(self):
        state = self.state
        self.check_the_rules(state)
        self.check_secrecy(public_view.public_view(state), state)
        for player in self.players():
            self.check_the_phone(public_view.player_view(state, player), state, player)
        if self.moves % 7 == 0:
            self.check_secrecy(self.screen_view(), state)  # and now and then, what the server really sends
        self.stop_at_the_moment_it_is()

    def check_the_rules(self, state):
        limits = settings.of(state)
        if state["phase"] != rules.LOBBY:
            assert_line_is_consistent(state)  # nobody holds two gifts, and no gift is held twice
            assert sorted(int(number) for number in state["gifts"]) == list(range(1, len(state["gifts"]) + 1))
        for player in state["players"].values():
            assert 0 <= player["steal_attempts_left"] <= limits["steal_attempts"]
        for gift in state["gifts"].values():
            assert gift["times_stolen"] <= limits["steals_before_a_gift_locks"]
            assert 0 <= gift.get("frozen_for_steals", 0) <= powers.FROZEN_FOR_STEALS
        steal = state["steal"]
        if steal is not None:
            assert steal["stealer"] != steal["owner"]
            assert state["gifts"][str(steal["gift"])]["holder"] == steal["owner"]
            assert not quick.is_open(state), "a snabbfråga and a steal at once"
        if state["phase"] == rules.LAST_CALL:
            assert len(state["gifts"]) == len(state["players"]) and state["line"] == []
        if state["phase"] == rules.ENDED:
            assert steal is None and rules.nobody_can_steal_any_more(state)

    def check_secrecy(self, view, state):
        for shown in view["players"]:
            assert "power" not in shown, "a held power reached a public view"
        steal = state["steal"]
        if steal is not None and not duel.duel_has_started(steal):
            assert view["steal"]["duel"] is None
            task = steal["duel"].get("task")
            assert task is None or task["text"] not in json.dumps(view)
        if steal is not None and duel.duel_has_started(steal):
            played = view["steal"]["duel"]
            if steal["duel"]["kind"] == duel.STAGE and steal["duel"]["status"] == duel.RUNNING:
                assert played["votes"] is None
            current = played.get("round")
            if current and current["is_open"]:
                assert current["answer"] is None and current["answers"] is None and current["crowd"] is None
                assert current["votes"] is None
        if steal is not None and view["steal"]["betting_open"]:
            assert view["steal"]["bets"] is None
        if quick.is_open(state):
            assert view["quick"]["answer"] is None and view["quick"]["answers"] is None
        assert (view["awards"] is not None) == (state["phase"] == rules.ENDED)

    def check_the_phone(self, view, state, player_id):
        self.check_secrecy(view, state)
        own = state["players"][player_id]["power"]
        assert (view["you"]["power"] or {}).get("kind") == (own or {}).get("kind")
        seen = json.dumps(view, ensure_ascii=False)
        for other in state["players"].values():
            theirs = other["power"]
            held_in_secret = other["id"] != player_id and theirs and not theirs["used"]
            if held_in_secret and theirs["kind"] != (own or {}).get("kind"):
                assert powers.POWERS[theirs["kind"]]["text"] not in seen, "a phone shows someone else's power"
        steal = state["steal"]
        current = steal and steal["duel"].get("round")
        assert view["you"]["struck_out"] == ((current or {}).get("struck_out") or {}).get(player_id, [])

    # --- the end ---------------------------------------------------------------------

    def check_the_end(self):
        state = self.state
        assert self.kinds_played == ALL_DUEL_KINDS, f"not played: {ALL_DUEL_KINDS - self.kinds_played}"
        assert self.powers_used == set(powers.POWERS), f"not used: {set(powers.POWERS) - self.powers_used}"
        assert self.saw_last_call and self.someone_said_done and len(state["gifts"]) == 6
        assert state["quick_log"], "no snabbfråga was asked"
        shown = self.screen_view()
        assert shown["phase"] == rules.ENDED and shown["awards"]
        counted_by_the_bots = {player: self.score.points[player] for player in state["players"]}
        assert shown["style"]["points"] == counted_by_the_bots, "the end screen's style points do not add up"
        recorded = list((self.data_folder / "states").iterdir())
        assert len(recorded) == len(self.live.history)
        after_a_restart = live_game.LiveGame(self.banks, self.data_folder / "photos", data_folder=self.data_folder)
        assert after_a_restart.state == state
