"""The one live game: the current state, who is listening, and the referee's clock.

The rules are pure; this is where they meet time, randomness, photos and
connected phones. Everything that reads or changes the game does it under one lock.
"""

from __future__ import annotations

import copy
import json
import math
import queue
import random
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from game import (
    asked,
    bets,
    duel,
    figures,
    host_actions,
    identity,
    personas,
    phone_duel,
    powers,
    public_view,
    quick,
    reactions,
    rounds,
    rules,
    settings,
    side,
    store,
)
from game.errors import require

PUBLIC, PLAYER, HOST = "public", "player", "host"
STATE_EVENT, GONE_EVENT, REACTION_EVENT = "state", "gone", "reaction"
# Sidospelet: its state ({"kind": "state"}) and the steering ({"kind": "input"}). Never part of the game's record.
SIDE_EVENT = "side"
SIDE_SCORES_FILE = "side-scores.json"

# Every change is recorded. The host's live list shows only the latest; the rest is one request away.
CHANGES_SHOWN_LIVE = 100


@dataclass(eq=False)
class Subscriber:
    """One open event stream: the big screen, a phone, or the host page."""

    kind: str
    player_id: str | None = None
    events: queue.Queue = field(default_factory=queue.Queue)


# Host actions that are one pure move on the state. Each takes the live game and the request's arguments.
HOST_MOVES: dict[str, Callable[["LiveGame", dict[str, Any]], dict[str, Any]]] = {
    "start": lambda live, a: powers.start_with_powers(live.state, live.rng),
    "last_call": lambda live, a: rules.last_call(live.state),
    "end": lambda live, a: rules.end(live.state),
    "skip_turn": lambda live, a: host_actions.skip_turn(live.state),
    "set_turn": lambda live, a: host_actions.set_turn(live.state, a["player"]),
    "rename": lambda live, a: host_actions.rename(live.state, a["player"], a["name"]),
    "give_back_steal_attempt": lambda live, a: host_actions.give_back_steal_attempt(live.state, a["player"]),
    "take_away_steal_attempt": lambda live, a: host_actions.take_away_steal_attempt(live.state, a["player"]),
    "move_gift": lambda live, a: host_actions.move_gift(live.state, int(a["gift"]), a["player"]),
    "delete_gift": lambda live, a: host_actions.delete_gift(live.state, int(a["gift"])),
    "replace_selfie": lambda live, a: host_actions.replace_selfie(
        live.state, a["player"], store.save_photo(live.photos_folder, a["photo"])
    ),
    "replace_gift_photo": lambda live, a: host_actions.replace_gift_photo(
        live.state, int(a["gift"]), store.save_photo(live.photos_folder, a["photo"])
    ),
    "cancel_duel": lambda live, a: host_actions.cancel_duel(live.state),
    "declare_winner": lambda live, a: host_actions.declare_duel_winner(live.state, a["player"]),
    "choose_category": lambda live, a: duel.choose_category(live.state, a["to"], live.banks, live.rng),
    # The duels are played in the room. The host starts them and says who took each round.
    "start_duel": lambda live, a: live.duel_started_with_its_first_question(),
    "award_round": lambda live, a: rounds.award_round(live.state, a.get("player")),
    "award_closest_guess": lambda live, a: rounds.award_closest_guess(live.state, a.get("guesses"), live.clock()),
    "next_round": lambda live, a: rounds.open_round(live.state, live.banks, live.rng, live.clock()),
    "reroll_task": lambda live, a: duel.reroll_task(live.state, live.banks, live.rng),
    # For a player without a phone, the host makes their moves. The same rules apply as for a phone.
    "unwrap_for": lambda live, a: rules.unwrap_gift(
        live.state, a["player"], store.save_photo(live.photos_folder, a["photo"])
    ),
    "steal_for": lambda live, a: rules.start_steal(live.state, a["player"], int(a["gift"]), live.rng, live.clock()),
}


class LiveGame:
    def __init__(
        self,
        banks: dict[str, Any],
        photos_folder: Path,
        *,
        clock: Callable[[], float] = time.time,
        rng: random.Random | None = None,
        result_pause: float = 8.0,
        data_folder: Path | None = None,
        play_url: str | None = None,
        asked_file: Path | None = None,
        quick_questions: bool = True,
        quick_pause: float = 6.0,
    ) -> None:
        self.banks = banks
        self.photos_folder = photos_folder
        self.clock = clock
        self.rng = rng or random.Random()
        self.result_pause = result_pause  # how long a duel's result stays up before the gifts move
        self.quick_questions = quick_questions  # snabbfrågor between duels; off, none is opened
        self.quick_pause = quick_pause  # from a settled steal to the snabbfråga after it
        self.lock = threading.RLock()
        self.state = rules.new_game()
        self.identity = identity.new_identity()
        self.subscribers: list[Subscriber] = []
        self.data_folder = data_folder  # None keeps the game in memory only (tests)
        self.play_url = play_url  # where phones join, as the QR code should spell it
        # Every change so far, oldest first: {id, label, at, minor}. The state after each one is on disk.
        self.history: list[dict[str, Any]] = []
        self._states_in_memory: dict[int, dict[str, Any]] = {}  # used only when there is no data folder
        # What earlier games asked, so this one does not ask it again. None keeps no memory (tests).
        self.asked_file = asked_file
        self.asked = self._load_what_was_asked()
        self._load_saved_game()
        if not self.history:
            self.state = asked.seeded(self.state, self.asked)
            self._record("new game")
        self._first_seen: dict[tuple, float] = {}
        self._last_reaction_at: dict[str, float] = {}
        self.side = SideRoom(self)

    # --- who is who ---------------------------------------------------------

    def player_for(self, token: str | None) -> str | None:
        """The player a phone's token stands for, if that player is still in the game."""
        with self.lock:
            player_id = identity.player_for_token(self.identity, token)
            return player_id if player_id in self.state["players"] else None

    def join(self, name: str, selfie_data_url: object, persona_id: object = None, figure: object = None) -> str:
        """A selfie, or else one of the Christmas figures, is the player's face."""
        with self.lock:
            took_a_selfie = bool(selfie_data_url)
            picked_a_figure = bool(figure)
            require(took_a_selfie or picked_a_figure, "Välj en julfigur eller ta en selfie för att vara med.")
            require(took_a_selfie or figures.is_a_figure(figure), "Den julfiguren finns inte. Välj en annan.")
            persona = self._persona_to_join_as(persona_id)
            rules.join(self.state, name, "checked-before-saving", persona)  # refuse before a photo is stored
            selfie = store.save_photo(self.photos_folder, selfie_data_url) if took_a_selfie else figures.photo_name(str(figure))
            new, player_id = rules.join(self.state, name, selfie, persona)
            self.identity, token = identity.issue_token(self.identity, player_id)
            self._commit(new, f"{new['players'][player_id]['name']} joined")
            return token

    def _persona_to_join_as(self, persona_id: object) -> dict[str, Any] | None:
        """With personas set up, everyone joins as one of them."""
        if not self.banks.get("personas"):
            return None
        persona = personas.persona_in(self.banks, str(persona_id or ""))
        require(persona is not None, "Välj vem du är först.")
        return personas.public(persona)

    def join_options(self) -> list[dict[str, Any]]:
        """The personas to pick from on the join page: names only, and whether someone took it already."""
        with self.lock:
            return [
                {"id": persona["id"], "name": persona["name"], "taken": rules.persona_is_taken(self.state, persona["id"])}
                for persona in self.banks.get("personas", [])
            ]

    def rejoin(self, code: str) -> str:
        """The new device gets the player; streams of the old device are told to let go."""
        with self.lock:
            self.identity, player_id, token = identity.redeem_rejoin_code(self.identity, code)
            self._tell_gone(player_id)
            self._save_identity()
            return token

    # --- player moves -------------------------------------------------------

    def unwrap(self, player_id: str, photo_data_url: object) -> None:
        with self.lock:
            rules.unwrap_gift(self.state, player_id, "checked-before-saving")
            photo = store.save_photo(self.photos_folder, photo_data_url)
            new = rules.unwrap_gift(self.state, player_id, photo)
            self._commit(new, f"{self._name(player_id)} unwrapped gift {new['players'][player_id]['gift']}")

    def steal(self, player_id: str, gift_number: int) -> None:
        with self.lock:
            new = rules.start_steal(self.state, player_id, gift_number, self.rng, self.clock())
            owner = self._name(new["steal"]["owner"])
            self._commit(new, f"{self._name(player_id)} started a steal of gift {gift_number} from {owner}")

    def start(self, player_id: str) -> None:
        """Any player can start the game: there is no host to wait for."""
        with self.lock:
            rules.player_in(self.state, player_id)
            self._commit(powers.start_with_powers(self.state, self.rng), f"{self._name(player_id)} started the game")

    def change_settings(self, changes: dict[str, Any]) -> None:
        """From the big screen's settings, before the start. Not a player's move, so it carries no name."""
        with self.lock:
            new = settings.change(self.state, changes)
            self._commit(new, "settings: " + ", ".join(f"{name} {value}" for name, value in changes.items()))

    def stop_stealing(self, player_id: str) -> None:
        with self.lock:
            self._commit(rules.stop_stealing(self.state, player_id), f"{self._name(player_id)} is done stealing")

    def pick_duel(self, player_id: str, category: str) -> None:
        with self.lock:
            new = phone_duel.pick_duel(self.state, player_id, category, self.banks, self.rng, self.clock())
            self._commit(new, f"{self._name(player_id)} picked {category}")

    def answer(self, player_id: str, value: Any, passing: bool = False) -> None:
        with self.lock:
            new = phone_duel.answer(self.state, player_id, value, self.clock(), passing=passing)
            self._commit(new, f"{self._name(player_id)} {'passed' if passing else 'answered'}")

    def vote(self, player_id: str, chosen_id: str) -> None:
        with self.lock:
            self._commit(phone_duel.vote(self.state, player_id, chosen_id), f"{self._name(player_id)} voted")

    def count_votes(self, player_id: str) -> None:
        with self.lock:
            self._commit(phone_duel.count_votes(self.state, player_id), f"{self._name(player_id)} counted the votes")

    def use_power(self, player_id: str, kind: str, args: dict[str, Any]) -> None:
        with self.lock:
            new = powers.use(self.state, player_id, kind, args, self.banks, self.rng, self.clock())
            self._commit(new, f"{self._name(player_id)} used {kind}")

    def next_round(self, player_id: str) -> None:
        with self.lock:
            new = phone_duel.next_round(self.state, player_id, self.banks, self.rng, self.clock())
            self._commit(new, f"{self._name(player_id)} opened the next round")

    def quick_answer(self, player_id: str, value: Any) -> None:
        with self.lock:
            new = quick.answer(self.state, player_id, value, self.clock())
            self._commit(new, f"{self._name(player_id)} answered the quick question")

    def place_bet(self, player_id: str, backed_id: str) -> None:
        with self.lock:
            new = bets.place_bet(self.state, player_id, backed_id)
            self._commit(new, f"{self._name(player_id)} bet on {self._name(backed_id)}")

    def react(self, player_id: str, emoji: object) -> None:
        """An emoji for the big screen. Not a change to the game: nothing is recorded, and one too soon is dropped."""
        with self.lock:
            rules.player_in(self.state, player_id)
            require(reactions.is_a_reaction(emoji), "Den reaktionen finns inte.")
            now = self.clock()
            if not reactions.may_react_again(self._last_reaction_at.get(player_id), now):
                return
            self._last_reaction_at[player_id] = now
            thrown = json.dumps({"player": player_id, "emoji": emoji})
            for subscriber in self.subscribers:
                if subscriber.kind == PUBLIC:
                    subscriber.events.put((REACTION_EVENT, thrown))

    # --- host ---------------------------------------------------------------

    def duel_started_with_its_first_question(self) -> dict[str, Any]:
        started = duel.begin_duel(self.state, self.banks, self.clock())
        is_played_in_rounds = started["steal"]["duel"]["kind"] in duel.ROUND_KINDS
        return rounds.open_round(started, self.banks, self.rng, self.clock()) if is_played_in_rounds else started

    def host(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            if action == "rejoin_code":
                rules.player_in(self.state, args["player"])
                self.identity, code = identity.issue_rejoin_code(self.identity, args["player"])
                self._save_identity()
                return {"code": code}
            if action == "undo":
                self._roll_back_to(int(args["id"]))
                return {}
            if action == "reset":
                self._reset()
                return {}
            if action == "add_player":
                new, player_id = host_actions.add_player_by_hand(self.state, args["name"])
                self._commit(new, f"host added {new['players'][player_id]['name']}")
                return {"player": player_id}
            if action == "remove_player":
                new = host_actions.remove_player(self.state, args["player"])
                removed_name = self._name(args["player"])
                self.identity = identity.forget_player(self.identity, args["player"])
                self._commit(new, f"host removed {removed_name}")
                self._tell_gone(args["player"])
                return {}
            require(action in HOST_MOVES, "Okänd värdåtgärd.")
            self._commit(HOST_MOVES[action](self, args), f"host: {action.replace('_', ' ')}")
            return {}

    def _roll_back_to(self, change_id: int) -> None:
        """Rewind: the game returns to how it was right after that change. Tokens are not rewound.

        The rewind is itself recorded as a new change, so nothing is lost and it can be rewound too.
        """
        matching = [change for change in self.history if change["id"] == change_id]
        require(bool(matching), "Den ändringen finns inte sparad.")
        state_then = self._recorded_state(change_id)
        require(state_then is not None, "Filen för den ändringen saknas.")
        self._first_seen.clear()
        self._commit(copy.deepcopy(state_then), f"rolled back to: {matching[0]['label']}")

    def _reset(self) -> None:
        """A fresh game for a rehearsal or a second round. Every phone has to join again."""
        for subscriber in [s for s in self.subscribers if s.kind == PLAYER]:
            subscriber.events.put((GONE_EVENT, "{}"))
            self.subscribers.remove(subscriber)
        self.identity = identity.new_identity()
        self._first_seen.clear()
        self._commit(asked.seeded(rules.new_game(), self.asked), "host: reset to a new game")

    # --- the referee's clock ------------------------------------------------

    def tick(self) -> None:
        """Closes a round whose time is up, and moves the gifts once a duel's result has been on the screens long
        enough. Between steals it opens and closes the snabbfrågor. Nothing else runs on a clock."""
        with self.lock:
            steal = self.state["steal"]
            now = self.clock()
            if steal is None:
                self._tick_between_steals(now)
                return
            if rounds.time_is_up(steal, now):
                self._commit(rounds.close_round_out_of_time(self.state, now), "round ran out of time")
                return
            result_is_on_the_screens = duel.duel_is_finished(steal) and not rounds.count_up_is_running(steal, now)
            result_has_been_shown = result_is_on_the_screens and self._has_lasted(
                ("result", steal["id"], bool(steal.get("rematched"))), self.result_pause, now
            )

            if result_has_been_shown:
                self._commit(rules.resolve_steal(self.state), "steal resolved")

    def _tick_between_steals(self, now: float) -> None:
        """A snabbfråga waits a moment after the steal before it opens, so the room sees where the gift went."""
        waiting_to_ask = ("quick", quick.steals_settled(self.state))
        self._first_seen = {seen: at for seen, at in self._first_seen.items() if seen == waiting_to_ask}
        if not self.quick_questions:
            return
        if quick.time_is_up(self.state, now):
            self._commit(quick.close_out_of_time(self.state, now), "quick question ran out of time")
        elif quick.is_due(self.state) and self._has_lasted(waiting_to_ask, self.quick_pause, now):
            self._commit(quick.open_question(self.state, self.banks, self.rng, now), "quick question opened")

    def _has_lasted(self, situation: tuple, seconds: float, now: float) -> bool:
        first_seen = self._first_seen.setdefault(situation, now)
        return now - first_seen >= seconds

    def run_clock(self, interval: float = 0.2) -> threading.Thread:
        def loop() -> None:
            while True:
                time.sleep(interval)
                self.tick()
                self.side.tick()

        thread = threading.Thread(target=loop, name="referee-clock", daemon=True)
        thread.start()
        return thread

    # --- listeners ----------------------------------------------------------

    def subscribe(self, kind: str, player_id: str | None = None) -> Subscriber:
        """A new stream gets the full current view at once, which is all a returning phone needs."""
        with self.lock:
            subscriber = Subscriber(kind, player_id)
            self.subscribers.append(subscriber)
            subscriber.events.put((STATE_EVENT, self._view_for(subscriber)))
            self.side.greet(subscriber)
            if kind == PLAYER:
                self._broadcast(only=HOST)
            return subscriber

    def unsubscribe(self, subscriber: Subscriber) -> None:
        with self.lock:
            if subscriber in self.subscribers:
                self.subscribers.remove(subscriber)
                if subscriber.kind == PLAYER:
                    self._broadcast(only=HOST)

    def version(self) -> int:
        """The number of the latest change. Pings carry it, so a page can tell that it missed one."""
        with self.lock:
            return self.history[-1]["id"]

    def connected_player_ids(self) -> set[str]:
        with self.lock:
            return {s.player_id for s in self.subscribers if s.kind == PLAYER and s.player_id}

    def _commit(self, new_state: dict[str, Any], label: str, minor: bool = False) -> None:
        self.state = new_state
        self._record(label, minor)
        self._save_identity()
        self._remember_what_was_asked()
        self._broadcast()

    # --- what earlier games asked ---------------------------------------------

    def _load_what_was_asked(self) -> asked.Asked:
        """The first time, the memory is built from the games already saved here, rehearsals included."""
        if self.asked_file is None:
            return {}
        remembered = asked.load(self.asked_file)
        if remembered is not None:
            return remembered
        saved_games = []
        if self.data_folder is not None:
            moved_aside = sorted(self.data_folder.parent.glob("backup-*-data"))
            saved_games = [folder / "states" for folder in [*moved_aside, self.data_folder]]
        remembered = asked.from_saved_games(saved_games, self.banks)
        asked.save(self.asked_file, remembered)
        return remembered

    def _remember_what_was_asked(self) -> None:
        if self.asked_file is None:
            return
        remembered = asked.remember(self.asked, self.state, self.banks)
        if remembered != self.asked:
            self.asked = remembered
            asked.save(self.asked_file, remembered)

    def _name(self, player_id: str) -> str:
        return self.state["players"][player_id]["name"]

    # --- the record of every change ------------------------------------------

    @property
    def _states_folder(self) -> Path | None:
        return self.data_folder / "states" if self.data_folder else None

    def _record(self, label: str, minor: bool = False, at: float | None = None) -> None:
        """Writes the current state as the next file. `minor` marks changes shown dimmed to the host."""
        change = {
            "id": self.history[-1]["id"] + 1 if self.history else 1,
            "label": label,
            "at": self.clock() if at is None else at,
            "minor": minor,
        }
        self.history.append(change)
        if self._states_folder:
            store.record_state(self._states_folder, change, self.state)
        else:
            self._states_in_memory[change["id"]] = self.state

    def _recorded_state(self, change_id: int) -> dict[str, Any] | None:
        if self._states_folder:
            return store.recorded_state(self._states_folder, change_id)
        return self._states_in_memory.get(change_id)

    def all_changes(self) -> list[dict[str, Any]]:
        """Newest first, for the host page's full list."""
        with self.lock:
            return list(reversed(self.history))

    def _save_identity(self) -> None:
        if self.data_folder:
            store.save_json(self.data_folder / "identity.json", self.identity)

    def _load_saved_game(self) -> None:
        """After a crash or restart the game goes on from the last recorded change, and phones keep their tokens."""
        if self.data_folder is None:
            return
        self.identity = store.load_json(self.data_folder / "identity.json") or identity.new_identity()
        self.history = store.recorded_changes(self._states_folder)
        if self.history:
            self.state = self._recorded_state(self.history[-1]["id"])
        else:
            self._take_over_a_game_saved_the_old_way()

    def _take_over_a_game_saved_the_old_way(self) -> None:
        """Games saved before every change became a file kept one state.json and the last 50 undo points."""
        for point in store.load_json(self.data_folder / "history.json") or []:
            self.state = point["state"]
            self._record(point["label"], at=point["at"])
        last_saved = store.load_json(self.data_folder / "state.json")
        if last_saved is not None and last_saved != self.state:
            self.state = last_saved
            self._record("game as it was when recording every change began")

    def _broadcast(self, only: str | None = None) -> None:
        for subscriber in self.subscribers:
            if only is None or subscriber.kind == only:
                subscriber.events.put((STATE_EVENT, self._view_for(subscriber)))

    def _tell_gone(self, player_id: str) -> None:
        """Ends the streams of a removed player, or of the device a player has moved away from."""
        for subscriber in [s for s in self.subscribers if s.player_id == player_id]:
            subscriber.events.put((GONE_EVENT, "{}"))
            self.subscribers.remove(subscriber)
        self._broadcast(only=HOST)

    def _view_for(self, subscriber: Subscriber) -> str:
        if subscriber.kind == HOST:
            view: dict[str, Any] = {
                "state": public_view.host_view(self.state),
                "connected": sorted(self.connected_player_ids()),
                "history": list(reversed(self.history[-CHANGES_SHOWN_LIVE:])),
                "history_total": len(self.history),
            }
        elif subscriber.kind == PLAYER:
            view = public_view.player_view(self.state, subscriber.player_id)
        else:
            view = public_view.public_view(self.state)
        view["about_us_questions"] = len(self.banks.get("about_us", []))
        view["result_pause"] = self.result_pause  # how long a result stays up, so the pages can show it running out
        view["now"] = self.clock()  # lets a page count down against the server's clock, not its own
        view["version"] = self.version()
        return json.dumps(view)


def _is_a_finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class SideRoom:
    """Sidospelet beside the live game. It has its own state and lock, and never changes the game's state or record.

    Lock order: the game's lock may be held when this lock is taken, never the other way round.
    """

    def __init__(self, live: LiveGame) -> None:
        self.live = live
        self.lock = threading.Lock()
        self._scores_file = live.data_folder / SIDE_SCORES_FILE if live.data_folder else None
        saved = store.load_json(self._scores_file) if self._scores_file else None
        self.side = side.new_side((saved or {}).get("table"))
        if saved and saved.get("match"):
            self.side["match"] = saved["match"]

    def _santa(self) -> tuple[str, dict[str, Any]]:
        with self.live.lock:
            return self.live.state["phase"], copy.deepcopy(self.live.state["players"])

    def join(self, player_id: str) -> None:
        santa_phase, players = self._santa()
        with self.lock:
            self._change(side.join(self.side, player_id, santa_phase), players)

    def leave(self, player_id: str) -> None:
        _, players = self._santa()
        with self.lock:
            self._change(side.leave(self.side, player_id), players)

    def hold(self, player_id: str, holding: bool, rtt: object, secure: bool = False) -> None:
        _, players = self._santa()
        with self.lock:
            self._change(side.hold(self.side, player_id, holding, rtt, secure), players)

    def go(self, player_id: str) -> None:
        _, players = self._santa()
        with self.lock:
            self._change(side.go(self.side, player_id, self.live.clock()), players)

    def steer(self, player_id: str, turn: object, seq: object, aim: object = None) -> None:
        """Passed straight on to the big screen: no state, no record, no copy. This is the hot path.

        A thumb sends a turn; a tilted phone sends an aim instead, the direction on the screen the pen should head.
        """
        side.member_in(self.side, player_id)
        require(isinstance(seq, int) and not isinstance(seq, bool), "Ogiltig styrning.")
        if aim is not None:
            require(_is_a_finite_number(aim), "Ogiltig styrning.")
            wrapped = math.remainder(float(aim), math.tau)
            steering = json.dumps({"kind": "input", "player": player_id, "aim": wrapped, "seq": seq})
        else:
            require(_is_a_finite_number(turn), "Ogiltig styrning.")
            steering = json.dumps({"kind": "input", "player": player_id, "turn": max(-1.0, min(1.0, float(turn))), "seq": seq})
        for subscriber in list(self.live.subscribers):
            if subscriber.kind == PUBLIC:
                subscriber.events.put((SIDE_EVENT, steering))

    def result(self, key: object, order: object) -> None:
        _, players = self._santa()
        names = {player_id: player["name"] for player_id, player in players.items()}
        with self.lock:
            self._change(side.result(self.side, key, order, self.live.clock(), names), players)
            self._save_scores()

    def tick(self) -> None:
        santa_phase, players = self._santa()
        with self.lock:
            new = side.tick(self.side, self.live.clock(), santa_phase, secrets.token_urlsafe(9), secrets.randbelow(2**31))
            if new is not self.side:
                self._change(new, players)

    def greet(self, subscriber: Subscriber) -> None:
        """A page that connects is told at once whether sidospelet is open. Called under the game's lock."""
        with self.lock:
            if subscriber.kind in (PUBLIC, PLAYER):
                subscriber.events.put((SIDE_EVENT, self._view(subscriber, self.live.state["players"])))

    def view_for_phone(self) -> dict[str, Any]:
        _, players = self._santa()
        with self.lock:
            return side.view(self.side, players, for_the_screen=False)

    def _change(self, new: side.Side, players: dict[str, Any]) -> None:
        was_open = self.side["open"]
        self.side = new
        if not (was_open or new["open"]):
            return
        for subscriber in list(self.live.subscribers):
            if subscriber.kind in (PUBLIC, PLAYER):
                subscriber.events.put((SIDE_EVENT, self._view(subscriber, players)))

    def _view(self, subscriber: Subscriber, players: dict[str, Any]) -> str:
        shown = side.view(self.side, players, for_the_screen=subscriber.kind == PUBLIC)
        shown["kind"] = "state"
        shown["now"] = self.live.clock()
        return json.dumps(shown)

    def _save_scores(self) -> None:
        if self._scores_file:
            store.save_json(self._scores_file, {"table": self.side["table"], "match": self.side["match"]})
