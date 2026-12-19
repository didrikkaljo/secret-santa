"""The best-of-three duels: maths, trivia, guesstimate, reaction, rock-paper-scissors and 50/50.

The two duelists answer on their phones and the rules judge, so nobody has to sit out as host:
- maths and trivia: a right answer takes the round; when both are right, the first one to answer. A duelist may
  pass: alone, a pass is a wrong answer; when both pass, the question is swapped and the round does not count;
- guesstimate: the closest guess, shown with the big screen's count-up from zero to the answer;
- reaction: the fastest tap after both phones turn green; a tap before green is a false start;
- rock-paper-scissors: the usual rules; a draw is played again and does not count as a round;
- 50/50: the others in the room vote on who matches the statement.

A round answered on the phones lasts ANSWER_SECONDS, so nobody can sit on a question. When the time is up, a duelist
who answered takes the round if the answer holds (a right answer, any guess, a real reaction, any pick); when nobody
answered, the round counts and nobody takes it.

In quiz and guesstimate rounds the room answers too, for stilpoäng: a right answer, or the room's closest guess.
The room's answers decide nothing in the duel, and they can be given only while the round is open.

An answer, a guess and the votes stay hidden until the round is closed.
A tie goes to the defender: equally close guesses, and a duel that ends level.
The host can still open a round and say who took it, to rescue a duel when a phone gives up.
"""

from __future__ import annotations

import copy
import math
import random
from typing import Any

from game import duel, questions
from game.errors import require

State = dict[str, Any]
Steal = dict[str, Any]

ROUNDS_IN_A_DUEL = 3
ROUNDS_TO_WIN = 2

# The big screen's count-up for a guesstimate round. No result is shown and no gift moves before it is over.
COUNT_UP_SECONDS = 8.0
CLOSEST_GUESS_SHOWN_SECONDS = 4.0

# A reaction faster than this is a guess, not a reaction: it counts as a false start.
FASTEST_HUMAN_REACTION_MS = 100
SLOWEST_REACTION_MS = 5000

# How long the duelists have to answer, from the moment the round opens.
ANSWER_SECONDS = 30.0
ANSWERED_BY_THE_ROOM_TOO = (duel.QUIZ, duel.GUESSTIMATE)

ROCK, SCISSORS, PAPER = "sten", "sax", "påse"
BEATS = {ROCK: SCISSORS, SCISSORS: PAPER, PAPER: ROCK}


# --- named conditions -------------------------------------------------------


def a_round_is_open(steal: Steal) -> bool:
    current = steal["duel"]["round"]
    return current is not None and current["is_open"]


def a_player_has_won_enough_rounds(steal: Steal) -> bool:
    return any(points >= ROUNDS_TO_WIN for points in steal["duel"]["score"].values())


def all_rounds_are_played(steal: Steal) -> bool:
    return steal["duel"]["rounds_played"] >= ROUNDS_IN_A_DUEL


def count_up_is_running(steal: Steal, now: float) -> bool:
    current = steal["duel"].get("round")
    has_a_count_up = current is not None and current.get("count_up") is not None
    return has_a_count_up and now < current["count_up"]["ends_at"]


def time_is_up(steal: Steal, now: float) -> bool:
    current = steal["duel"].get("round")
    has_a_time_limit = current is not None and current["is_open"] and current.get("answer_by") is not None
    return has_a_time_limit and now >= current["answer_by"]


def the_room_may_answer(steal: Steal, player_id: str) -> bool:
    return steal["duel"]["kind"] in ANSWERED_BY_THE_ROOM_TOO and not duel.is_duelist(steal, player_id)


def is_a_guess(value: Any) -> bool:
    is_a_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    return is_a_number and math.isfinite(value) and value >= 0


def is_a_reaction_time(value: Any) -> bool:
    """None is a false start; anything else is the milliseconds from green to the tap."""
    return value is None or (is_a_guess(value) and value <= SLOWEST_REACTION_MS)


def is_a_false_start(reaction_ms: float | None) -> bool:
    return reaction_ms is None or reaction_ms < FASTEST_HUMAN_REACTION_MS


def both_duelists_have_answered(steal: Steal) -> bool:
    return {steal["stealer"], steal["owner"]} <= set(steal["duel"]["round"]["answers"])


def both_duelists_passed(steal: Steal) -> bool:
    return all(answer.get("passed") for answer in steal["duel"]["round"]["answers"].values())


def is_the_right_answer(given: Any, right: str) -> bool:
    """Case, spaces and a trailing full stop do not matter. A typed number matches however it is written."""
    def plain(text: Any) -> str:
        return " ".join(str(text).casefold().split()).rstrip(".").replace(",", ".")

    given_plain, right_plain = plain(given), plain(right)
    if given_plain == right_plain:
        return True
    try:
        return float(given_plain) == float(right_plain)
    except ValueError:
        return False


def _running_round_duel(state: State) -> Steal:
    steal = duel.running_steal(state)
    require(steal["duel"]["kind"] in duel.ROUND_KINDS, "Den här duellen spelas inte i ronder.")
    require(duel.duel_is_running(steal), "Duellen pågår inte.")
    return steal


def _open_round_of(state: State) -> Steal:
    steal = _running_round_duel(state)
    require(a_round_is_open(steal), "Ingen rond är öppen.")
    return steal


# --- opening a round ----------------------------------------------------------


def open_round(state: State, banks: dict[str, Any], rng: random.Random, now: float = 0.0) -> State:
    """The question is drawn here, so it cannot leak before its round starts."""
    steal = _running_round_duel(state)
    require(not a_round_is_open(steal), "Ronden är inte slut än.")
    require(not count_up_is_running(steal, now), "Vänta tills storskärmen har räknat klart.")
    new = copy.deepcopy(state)
    played = new["steal"]["duel"]
    asked = questions.draw_question(new, duel.category_of(played), banks, rng)
    round_before = played["round"]
    if round_before is not None:
        played["closed_rounds"].append(round_before)  # kept so the screens can still show its answer
    played["rounds_opened"] = played.get("rounds_opened", played["rounds_played"]) + 1
    answered_on_the_phones = played["kind"] in duel.ANSWERED_ON_THE_PHONES
    played["round"] = {
        "number": played["rounds_opened"],
        "winner": None,
        "is_open": True,
        "answers": {},
        "votes": {},
        "crowd": {},
        "answer_by": now + ANSWER_SECONDS if answered_on_the_phones else None,
        **asked,
    }
    return new


# --- the duelists answer on their phones -------------------------------------


def submit_answer(state: State, player_id: str, value: Any, now: float, *, passing: bool = False) -> State:
    """One answer per duelist per round. The round is judged the moment the second answer arrives."""
    steal = _open_round_of(state)
    kind = steal["duel"]["kind"]
    require(not time_is_up(steal, now), "Tiden är ute.")
    if the_room_may_answer(steal, player_id):
        return _answer_from_the_room(state, player_id, value, now)
    require(duel.is_duelist(steal, player_id), "Den här ronden är bara för duellanterna. Luta dig tillbaka.")
    require(kind in duel.ANSWERED_ON_THE_PHONES, "Den här ronden avgörs av de andras röster.")
    require(player_id not in steal["duel"]["round"]["answers"], "Du har redan svarat i den här ronden. Inga ångerknappar.")
    require(not passing or kind == duel.QUIZ, "Det går bara att passa på frågor.")
    value = None if passing else _checked_answer(kind, value)

    new = copy.deepcopy(state)
    new_steal = new["steal"]
    new_steal["duel"]["round"]["answers"][player_id] = {"value": value, "at": now, "passed": passing}
    if both_duelists_have_answered(new_steal):
        _judge_answers(new_steal, now)
    return new


def _answer_from_the_room(state: State, player_id: str, value: Any, now: float) -> State:
    steal = state["steal"]
    require(player_id not in steal["duel"]["round"].get("crowd", {}), "Du har redan svarat. Nu får duellanterna svettas.")
    value = _checked_answer(steal["duel"]["kind"], value)
    new = copy.deepcopy(state)
    new["steal"]["duel"]["round"].setdefault("crowd", {})[player_id] = {"value": value, "at": now}  # a round saved before the room could answer has none
    return new


def close_round_out_of_time(state: State, now: float) -> State:
    """The referee's clock calls this when a round's time is up. See the module docstring for who takes it."""
    steal = _open_round_of(state)
    require(time_is_up(steal, now), "Tiden är inte ute än.")
    new = copy.deepcopy(state)
    new_steal = new["steal"]
    answers = new_steal["duel"]["round"]["answers"]
    if both_duelists_have_answered(new_steal):
        _judge_answers(new_steal, now)
        return new
    only_one_answered = len(answers) == 1
    in_time = next(iter(answers)) if only_one_answered else None
    takes_it = in_time if in_time is not None and _answer_holds(new_steal, in_time) else None
    _close_round(new_steal, takes_it)
    new_steal["duel"]["round"]["out_of_time"] = True
    return new


def _answer_holds(steal: Steal, player_id: str) -> bool:
    current = steal["duel"]["round"]
    given = current["answers"][player_id]
    kind = steal["duel"]["kind"]
    if kind == duel.QUIZ:
        return not given.get("passed") and is_the_right_answer(given["value"], current["answer"])
    if kind == duel.REACTION:
        return not is_a_false_start(given["value"])
    return True


def room_scorers(a_round: dict[str, Any], kind: str) -> list[str]:
    """Who in the room earned a stilpoäng in a closed round: a right answer, or the room's closest guess."""
    crowd = a_round.get("crowd") or {}
    round_counts = not a_round["is_open"] and a_round.get("counted", True) and a_round.get("answer") is not None
    if not crowd or not round_counts:
        return []
    answer = a_round["answer"]
    if kind != duel.GUESSTIMATE:
        return sorted(player for player, given in crowd.items() if is_the_right_answer(given["value"], answer))
    off_by = {player: abs(given["value"] - answer) for player, given in crowd.items()}
    closest = min(off_by.values())
    return sorted(player for player, distance in off_by.items() if distance == closest)


def _checked_answer(kind: str, value: Any) -> Any:
    if kind == duel.QUIZ:
        require(value is not None and str(value).strip() != "", "Skriv eller välj ett svar.")
        return str(value).strip()[:80]
    if kind == duel.GUESSTIMATE:
        require(is_a_guess(value), "Skriv ett tal. Noll går bra, minus går inte.")
        return value
    if kind == duel.REACTION:
        require(is_a_reaction_time(value), "Det där ser inte ut som en reaktionstid.")
        return value
    require(value in BEATS, "Välj sten, sax eller påse.")
    return value


def _judge_answers(steal: Steal, now: float) -> None:
    """Changes the steal in place (only ever called on a copy)."""
    stealer, owner = steal["stealer"], steal["owner"]
    current = steal["duel"]["round"]
    given = {player: current["answers"][player]["value"] for player in (stealer, owner)}
    kind = steal["duel"]["kind"]

    if kind == duel.GUESSTIMATE:
        _judge_closest_guess(steal, given, now)
    elif kind == duel.QUIZ and both_duelists_passed(steal):
        _close_round(steal, None, counts_as_a_round=False)  # a new question, as if this one was never asked
    elif kind == duel.QUIZ:
        _close_round(steal, _first_right_answer(steal))
    elif kind == duel.REACTION:
        _close_round(steal, _fastest_reaction(given, stealer, owner))
    else:
        winner = _rock_paper_scissors_winner(given, stealer, owner)
        _close_round(steal, winner, counts_as_a_round=winner is not None)


def _first_right_answer(steal: Steal) -> str | None:
    current = steal["duel"]["round"]
    right = [
        (answer["at"], player)
        for player, answer in current["answers"].items()
        if not answer.get("passed") and is_the_right_answer(answer["value"], current["answer"])
    ]
    return min(right)[1] if right else None


def _fastest_reaction(reaction_ms: dict[str, float | None], stealer: str, owner: str) -> str | None:
    stealer_false_start, owner_false_start = is_a_false_start(reaction_ms[stealer]), is_a_false_start(reaction_ms[owner])
    if stealer_false_start and owner_false_start:
        return None
    if stealer_false_start or owner_false_start:
        return owner if stealer_false_start else stealer
    if reaction_ms[stealer] == reaction_ms[owner]:
        return None
    return stealer if reaction_ms[stealer] < reaction_ms[owner] else owner


def _rock_paper_scissors_winner(picks: dict[str, str], stealer: str, owner: str) -> str | None:
    if picks[stealer] == picks[owner]:
        return None
    return stealer if BEATS[picks[stealer]] == picks[owner] else owner


# --- the room votes on a 50/50 round ------------------------------------------


def voters(state: State, steal: Steal) -> list[str]:
    """Everyone but the two duelists. In a game of two, the duelists vote themselves."""
    others = [player_id for player_id in state["players"] if not duel.is_duelist(steal, player_id)]
    return others or [steal["stealer"], steal["owner"]]


def majority_of(votes: dict[str, str], steal: Steal) -> str | None:
    """None when the votes are level."""
    for_stealer = sum(1 for chosen in votes.values() if chosen == steal["stealer"])
    for_owner = sum(1 for chosen in votes.values() if chosen == steal["owner"])
    if for_stealer == for_owner:
        return None
    return steal["stealer"] if for_stealer > for_owner else steal["owner"]


def vote_on_round(state: State, voter_id: str, chosen_id: str) -> State:
    steal = _open_round_of(state)
    require(steal["duel"]["kind"] == duel.FIFTY_FIFTY, "Den här ronden besvaras av duellanterna.")
    _require_a_valid_vote(state, steal, steal["duel"]["round"]["votes"], voter_id, chosen_id)
    new = copy.deepcopy(state)
    new_steal = new["steal"]
    new_steal["duel"]["round"]["votes"][voter_id] = chosen_id
    if set(voters(new, new_steal)) <= set(new_steal["duel"]["round"]["votes"]):
        _close_round(new_steal, majority_of(new_steal["duel"]["round"]["votes"], new_steal))
    return new


def count_round_votes(state: State) -> State:
    """Closes the vote with the votes cast so far, for when someone has put their phone away."""
    steal = _open_round_of(state)
    require(steal["duel"]["kind"] == duel.FIFTY_FIFTY, "Den här ronden besvaras av duellanterna.")
    votes = steal["duel"]["round"]["votes"]
    require(bool(votes), "Ingen har röstat än.")
    new = copy.deepcopy(state)
    _close_round(new["steal"], majority_of(votes, new["steal"]))
    return new


def _require_a_valid_vote(state: State, steal: Steal, votes: dict[str, str], voter_id: str, chosen_id: str) -> None:
    require(voter_id in voters(state, steal), "Duellanterna röstar inte. Ni får heja högt i stället.")
    require(voter_id not in votes, "Du har redan röstat. En röst per person, även i den här familjen.")
    require(duel.is_duelist(steal, chosen_id), "Rösta på en av duellanterna.")


# --- the host's rescue ----------------------------------------------------------


def award_round(state: State, winner_id: str | None) -> State:
    """The host's call. Nobody takes the round when neither player got it, or when they are equal."""
    steal = _open_round_of(state)
    nobody_took_the_round = winner_id is None
    require(
        nobody_took_the_round or duel.is_duelist(steal, winner_id),
        "Ronden går till en av duellanterna, eller till ingen.",
    )
    new = copy.deepcopy(state)
    _close_round(new["steal"], winner_id)
    return new


def award_closest_guess(state: State, guesses: dict[str, float], now: float) -> State:
    """A guesstimate round, typed in by the host. Equally close guesses give the round to the defender."""
    steal = _open_round_of(state)
    require(steal["duel"]["kind"] == duel.GUESSTIMATE, "Bara en gissa siffran-rond avgörs med gissningar.")
    stealer, owner = steal["stealer"], steal["owner"]
    both_duelists_guessed = isinstance(guesses, dict) and set(guesses) == {stealer, owner}
    require(both_duelists_guessed, "Skriv in en gissning för var och en av duellanterna.")
    require(all(is_a_guess(guess) for guess in guesses.values()), "Skriv ett tal. Noll går bra, minus går inte.")
    new = copy.deepcopy(state)
    _judge_closest_guess(new["steal"], guesses, now)
    return new


# --- closing a round (each changes the steal in place, only ever on a copy) -------


def _judge_closest_guess(steal: Steal, guesses: dict[str, float], now: float) -> None:
    stealer, owner = steal["stealer"], steal["owner"]
    answer = steal["duel"]["round"]["answer"]
    stealer_is_off_by = abs(guesses[stealer] - answer)
    owner_is_off_by = abs(guesses[owner] - answer)
    stealer_is_strictly_closer = stealer_is_off_by < owner_is_off_by
    closest = stealer if stealer_is_strictly_closer else owner  # a tie goes to the defender

    _close_round(steal, closest)
    judged = steal["duel"]["round"]
    judged["guesses"] = dict(guesses)
    judged["guesses_were_equally_close"] = stealer_is_off_by == owner_is_off_by
    counter_stops_at = now + COUNT_UP_SECONDS
    judged["count_up"] = {
        "starts_at": now,
        "stops_at": counter_stops_at,
        "ends_at": counter_stops_at + CLOSEST_GUESS_SHOWN_SECONDS,
    }


def _close_round(steal: Steal, winner_id: str | None, *, counts_as_a_round: bool = True) -> None:
    """Finishes the duel when it is decided. A round that does not count (a drawn rock-paper-scissors) is replayed."""
    played = steal["duel"]
    played["round"]["is_open"] = False
    played["round"]["winner"] = winner_id
    played["round"]["counted"] = counts_as_a_round
    if counts_as_a_round:
        played["rounds_played"] += 1
    somebody_took_the_round = winner_id is not None
    if somebody_took_the_round:
        played["score"][winner_id] = played["score"].get(winner_id, 0) + 1

    duel_is_decided = a_player_has_won_enough_rounds(steal) or all_rounds_are_played(steal)
    if duel_is_decided:
        winner = duel.winner_or_owner_on_draw(
            steal,
            stealer_points=played["score"].get(steal["stealer"], 0),
            owner_points=played["score"].get(steal["owner"], 0),
        )
        duel.finish(steal, winner)
