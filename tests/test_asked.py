"""A new game does not ask what earlier games, rehearsals included, have already asked."""

from __future__ import annotations

import random

from game import asked, duel, rules
from game.live import LiveGame
from tests.helpers import BANKS, TurnsInArrivalOrder


def a_game_that_asked_a_trivia_question(tmp_path, asked_file):
    """Three players, every gift unwrapped, and a trivia duel with its first question on the table."""
    clock = [0.0]
    live = LiveGame(BANKS, tmp_path / "photos", clock=lambda: clock[0], rng=random.Random(4), asked_file=asked_file)
    ids = []
    for name in ["Ada", "Bo", "Cy"]:
        live.state, player_id = rules.join(live.state, name, "s.jpg")
        ids.append(player_id)
    live.state = rules.start(live.state, TurnsInArrivalOrder())
    for player_id in ids:
        live.state = rules.unwrap_gift(live.state, player_id, "g.jpg")
    live.steal(ids[1], 1)
    clock[0] = 100.0  # the takeover is over
    live.pick_duel(ids[0], duel.TRIVIA)
    return live, live.state["steal"]["duel"]["round"]["question"]


def asked_ids(question_text):
    return next(q["id"] for q in BANKS["trivia"] if q["question"] == question_text)


def test_a_question_asked_in_one_game_counts_as_used_in_the_next(tmp_path):
    asked_file = tmp_path / "asked-questions.json"
    _, question = a_game_that_asked_a_trivia_question(tmp_path, asked_file)
    assert asked_ids(question) in asked.load(asked_file)["used_trivia_ids"]

    next_game = LiveGame(BANKS, tmp_path / "photos2", asked_file=asked_file)
    assert asked_ids(question) in next_game.state["used_trivia_ids"]


def test_a_reset_game_remembers_what_was_asked(tmp_path):
    asked_file = tmp_path / "asked-questions.json"
    live, question = a_game_that_asked_a_trivia_question(tmp_path, asked_file)
    live.host("reset", {})
    assert asked_ids(question) in live.state["used_trivia_ids"]


def test_a_bank_asked_in_full_starts_over():
    every_trivia_id = [q["id"] for q in BANKS["trivia"]]
    remembered = asked.remember({"used_trivia_ids": every_trivia_id[:-1]}, {"used_trivia_ids": [every_trivia_id[-1]]}, BANKS)
    assert remembered["used_trivia_ids"] == [every_trivia_id[-1]]


def test_the_memory_is_built_from_the_games_already_saved_here(tmp_path):
    data = tmp_path / "data"
    rehearsal, question = a_game_that_asked_a_trivia_question(tmp_path, asked_file=None)
    rehearsal.data_folder = data
    rehearsal._record("saved for the test")  # writes the rehearsal's latest state into data/states
    data.rename(tmp_path / "backup-2026-12-19-120000-data")

    asked_file = tmp_path / "asked-questions.json"
    evening = LiveGame(BANKS, tmp_path / "photos3", data_folder=tmp_path / "data", asked_file=asked_file)
    assert asked_ids(question) in evening.state["used_trivia_ids"]


def test_without_a_memory_file_nothing_is_remembered(tmp_path):
    live = LiveGame(BANKS, tmp_path / "photos")
    assert live.state["used_trivia_ids"] == []
