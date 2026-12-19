import json

import pytest

from game import live as live_game
from game import qr, store
from game.errors import RuleError
from tests.helpers import BANKS, TurnsInArrivalOrder
from tests.test_server import A_PHOTO, Clock


def table(tmp_path):
    return live_game.LiveGame(
        BANKS, tmp_path / "photos", clock=Clock(), rng=TurnsInArrivalOrder(3), data_folder=tmp_path
    )


def seated(live, *names):
    return {name: live.player_for(live.join(name, A_PHOTO)) for name in names}


def test_a_restart_brings_back_the_game_and_phones_keep_their_tokens(tmp_path):
    before = table(tmp_path)
    token = before.join("Ada", A_PHOTO)
    before.join("Bo", A_PHOTO)
    before.host("start", {})
    before.unwrap(before.player_for(token), A_PHOTO)

    after = table(tmp_path)  # a new process reading the same folder
    assert after.state == before.state
    assert after.player_for(token) == before.player_for(token)
    assert [point["label"] for point in after.history] == [point["label"] for point in before.history]
    after.host("skip_turn", {})  # and it can go on from there
    assert after.history[-1]["id"] == before.history[-1]["id"] + 1


def test_undo_returns_the_game_to_right_after_an_earlier_change(tmp_path):
    live = table(tmp_path)
    ids = seated(live, "Ada", "Bo", "Cy")
    live.host("start", {})
    live.unwrap(ids["Ada"], A_PHOTO)
    after_first_gift = live.history[-1]
    assert after_first_gift["label"] == "Ada unwrapped gift 1"
    photo = live.state["gifts"]["1"]["photo"]
    live.unwrap(ids["Bo"], A_PHOTO)
    live.host("move_gift", {"gift": 2, "player": ids["Cy"]})

    live.host("undo", {"id": after_first_gift["id"]})
    assert list(live.state["gifts"]) == ["1"] and live.state["line"][0] == ids["Bo"]
    assert (tmp_path / "photos" / photo).is_file()  # undo leaves photos in place
    assert live.history[-1]["label"] == "rolled back to: Ada unwrapped gift 1"

    undo_of_the_undo = live.history[-2]["id"]  # the roll back is itself a change that can be undone
    live.host("undo", {"id": undo_of_the_undo})
    assert live.state["gifts"]["2"]["holder"] == ids["Cy"]


def test_undo_does_not_log_phones_out(tmp_path):
    live = table(tmp_path)
    token = live.join("Ada", A_PHOTO)
    live.join("Bo", A_PHOTO)
    point = live.history[-1]["id"]
    live.host("start", {})
    live.host("undo", {"id": point})
    assert live.state["phase"] == "lobby" and live.player_for(token) is not None


def test_every_change_is_a_file_named_by_its_number_and_what_happened(tmp_path):
    live = table(tmp_path)
    ids = seated(live, "Ada", "Bo", "Cy")
    live.host("start", {})
    live.unwrap(ids["Ada"], A_PHOTO)
    live.steal(ids["Bo"], 1)
    live.host("choose_category", {"to": "stage"})
    live.clock = lambda: live.state["steal"]["takeover_ends_at"]
    live.host("start_duel", {})
    live.host("declare_winner", {"player": ids["Bo"]})

    files = sorted(path.name for path in (tmp_path / "states").iterdir())
    assert files[:6] == [
        "000001-new-game.json",
        "000002-ada-joined.json",
        "000003-bo-joined.json",
        "000004-cy-joined.json",
        "000005-host-start.json",
        "000006-ada-unwrapped-gift-1.json",
    ]
    assert files[-2:] == ["000009-host-start-duel.json", "000010-host-declare-winner.json"]
    assert len(files) == len(live.history) == 10
    assert store.recorded_state(tmp_path / "states", 10) == live.state
    assert store.recorded_state(tmp_path / "states", 5)["gifts"] == {}


def test_after_a_restart_the_game_can_be_rewound_to_any_change_however_old(tmp_path):
    before = table(tmp_path)
    ids = seated(before, "Ada", "Bo")
    for round_number in range(120):
        before.host("rename", {"player": ids["Ada"], "name": f"Ada {round_number}"})
    files_before = len(list((tmp_path / "states").iterdir()))

    after = table(tmp_path)  # a new process reading the same folder
    assert len(after.history) == files_before == 123
    after.host("undo", {"id": 4})  # the very first rename
    assert after.state["players"][ids["Ada"]]["name"] == "Ada 0"
    after.host("undo", {"id": 1})  # all the way back to the empty game
    assert after.state["players"] == {}
    assert len(list((tmp_path / "states").iterdir())) == files_before + 2  # rewinding adds, never deletes
    with pytest.raises(RuleError, match="ändringen finns inte"):
        after.host("undo", {"id": 9999})


def test_the_host_sees_the_latest_changes_live_and_can_ask_for_all(tmp_path):
    live = table(tmp_path)
    ids = seated(live, "Ada", "Bo")
    for round_number in range(120):
        live.host("rename", {"player": ids["Ada"], "name": f"Ada {round_number}"})
    view = json.loads(live.subscribe(live_game.HOST).events.get_nowait()[1])
    assert len(view["history"]) == live_game.CHANGES_SHOWN_LIVE and view["history_total"] == 123
    assert view["history"][0]["id"] == 123 and "state" not in view["history"][0]
    assert [change["id"] for change in live.all_changes()] == list(range(123, 0, -1))


def test_a_game_saved_the_old_way_is_taken_over_without_losing_it(tmp_path):
    state = {"phase": "lobby", "players": {}, "marker": "current"}
    store.save_json(tmp_path / "state.json", state)
    store.save_json(tmp_path / "history.json", [{"id": 7, "label": "old point", "at": 5.0, "state": {"marker": "old"}}])
    live = table(tmp_path)
    assert live.state == state
    assert [change["label"] for change in live.history] == [
        "old point",
        "game as it was when recording every change began",
    ]
    assert store.recorded_state(tmp_path / "states", 1) == {"marker": "old"}


def test_reset_gives_a_new_game_and_every_phone_joins_again(tmp_path):
    live = table(tmp_path)
    token = live.join("Ada", A_PHOTO)
    live.host("reset", {})
    assert live.state["players"] == {} and live.player_for(token) is None
    assert live.join("Ada", A_PHOTO)


def test_a_qr_code_has_the_fixed_patterns_of_the_standard_and_grows_with_the_text():
    short = qr.matrix("http://192.168.1.20:8080/play")
    long = qr.matrix("http://192.168.1.20:8080/play?rejoin=abcdefghijkl")
    assert len(short) == 25 and len(long) == 29  # versions 2 and 3
    for modules in (short, long):
        size = len(modules)
        finder = [[max(abs(x - 3), abs(y - 3)) != 2 for x in range(7)] for y in range(7)]
        for left, top in ((0, 0), (size - 7, 0), (0, size - 7)):
            assert [row[left : left + 7] for row in modules[top : top + 7]] == finder
        assert all(modules[6][i] == (i % 2 == 0) for i in range(8, size - 8))  # timing pattern
        assert modules[size - 8][8]  # the always-dark module
    assert qr.svg("hello").startswith("<svg")
    with pytest.raises(ValueError):
        qr.matrix("x" * 107)


def test_the_host_can_make_every_move_for_a_player_without_a_phone(tmp_path):
    live = table(tmp_path)
    ids = seated(live, "Ada", "Bo")
    grandma = live.host("add_player", {"name": "Grandma"})["player"]
    live.host("start", {})
    live.unwrap(ids["Ada"], A_PHOTO)
    live.unwrap(ids["Bo"], A_PHOTO)
    live.host("unwrap_for", {"player": grandma, "photo": A_PHOTO})
    assert live.state["gifts"]["3"]["holder"] == grandma

    live.host("steal_for", {"player": grandma, "gift": 1})
    live.host("choose_category", {"to": "stage"})
    assert live.state["steal"]["stealer"] == grandma and live.state["steal"]["duel"]["kind"] == "stage"
    with pytest.raises(RuleError, match="inga stöldförsök kvar"):
        live.host("cancel_duel", {}) or live.host("take_away_steal_attempt", {"player": grandma}) or live.host(
            "take_away_steal_attempt", {"player": grandma}
        ) or live.host(
            "steal_for", {"player": grandma, "gift": 2}
        )
