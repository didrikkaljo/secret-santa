"""Whole evenings played by six bots, one per seed, and the screen tour's stops. What is played and checked is in
`tests/evening.py`."""

from __future__ import annotations

import pytest

from tests.evening import STOPS, Evening, Stopped

SEEDS = list(range(1, 21))


@pytest.mark.parametrize("seed", SEEDS)
def test_six_bots_play_a_whole_evening_from_their_phones_and_the_rules_hold_after_every_move(tmp_path, seed):
    evening = Evening(tmp_path / "data", seed)
    try:
        evening.play()
        evening.check_the_end()
    finally:
        evening.close()


@pytest.mark.parametrize("moment", STOPS)
def test_the_screen_tour_reaches_every_moment_it_can_stop_at(tmp_path, moment):
    evening = Evening(tmp_path / "data", 1, stop_at=moment)
    try:
        with pytest.raises(Stopped):
            evening.play()
    finally:
        evening.close()
