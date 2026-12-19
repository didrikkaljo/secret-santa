"""Sidospelet: the rules on their own, then whole rounds over real HTTP beside a game of Secret Santa."""

from __future__ import annotations

import http.client
import json
import shutil
import ssl
import threading

import pytest

import server
from game import side
from game import live as live_game
from game.errors import RuleError
from tests.test_server import HOST_KEY, Table, everything_sent_to, seated

KEY, SEED = "round-key", 7


def opened_by(*player_ids):
    room = side.new_side()
    for player_id in player_ids:
        room = side.join(room, player_id, "lobby")
    return room


def holding(room, *player_ids):
    for player_id in player_ids:
        room = side.hold(room, player_id, True)
    return room


def running(*player_ids, now=100.0):
    room = holding(opened_by(*player_ids), *player_ids)
    room = side.go(room, player_ids[0], now)
    return side.tick(room, now + side.COUNTDOWN_SECONDS, "lobby", KEY, SEED)


# --- the rules ---------------------------------------------------------------


def test_sidospelet_opens_only_before_and_after_the_gifts():
    for santa_phase in ("picking", "last_call"):
        with pytest.raises(RuleError):
            side.join(side.new_side(), "p1", santa_phase)
    assert side.join(side.new_side(), "p1", "ended")["open"]


def test_starting_secret_santa_closes_sidospelet_and_drops_the_round():
    room = running("p1", "p2")
    closed = side.tick(room, 101.0, "picking", KEY, SEED)
    assert not closed["open"] and closed["round"] is None and closed["members"] == {}


def test_the_last_one_out_closes_it():
    room = side.leave(side.leave(opened_by("p1", "p2"), "p1"), "p2")
    assert not room["open"]


def test_it_takes_two_to_start_a_countdown():
    with pytest.raises(RuleError):
        side.go(opened_by("p1"), "p1", 0.0)


def test_only_those_holding_a_thumb_when_the_countdown_ends_are_in_the_round():
    room = holding(opened_by("p1", "p2", "p3"), "p1", "p3")
    room = side.go(room, "p2", 10.0)
    still_counting = side.tick(room, 14.9, "lobby", KEY, SEED)
    assert still_counting["phase"] == side.COUNTDOWN
    started = side.tick(room, 15.0, "lobby", KEY, SEED)
    assert started["phase"] == side.RUNNING and started["round"]["players"] == ["p1", "p3"]


def test_a_countdown_with_fewer_than_two_thumbs_comes_to_nothing():
    room = side.go(holding(opened_by("p1", "p2"), "p1"), "p1", 0.0)
    after = side.tick(room, 5.0, "lobby", KEY, SEED)
    assert after["phase"] == side.LOBBY and after["round"] is None and after["notice"]


def test_a_player_scores_one_point_for_every_player_out_before_them_and_ties_score_alike():
    assert side.points_for([["a"], ["b", "c"], ["d"]]) == {"a": 0, "b": 1, "c": 1, "d": 3}


def test_a_result_needs_the_rounds_key_and_exactly_the_players_in_it():
    room = running("p1", "p2", "p3")
    with pytest.raises(RuleError):
        side.result(room, "wrong", [["p1"], ["p2"], ["p3"]], 120.0, {})
    with pytest.raises(RuleError):
        side.result(room, KEY, [["p1"], ["p2"]], 120.0, {})


def test_results_stay_up_for_a_while_and_then_the_lobby_returns():
    room = side.result(running("p1", "p2"), KEY, [["p1"], ["p2"]], 120.0, {})
    assert room["phase"] == side.RESULTS and room["last_result"]["points"] == {"p1": 0, "p2": 1}
    assert side.tick(room, 120.0 + side.RESULTS_SECONDS, "lobby", KEY, SEED)["phase"] == side.LOBBY


def test_an_aborted_round_scores_nothing():
    room = side.result(running("p1", "p2"), KEY, [], 120.0, {})
    assert room["phase"] == side.LOBBY and room["match"]["rounds_played"] == 0


def test_a_round_the_screen_never_reports_is_dropped():
    room = running("p1", "p2", now=100.0)
    later = side.tick(room, 105.0 + side.LONGEST_ROUND_SECONDS, "lobby", KEY, SEED)
    assert later["phase"] == side.LOBBY and later["round"] is None


def test_after_five_rounds_the_most_points_win_the_match_and_a_tie_shares_it():
    room = opened_by("p1", "p2", "p3")
    names = {"p1": "Linus", "p2": "Hedvig", "p3": "Stella"}
    orders = [
        [["p3"], ["p2"], ["p1"]],
        [["p3"], ["p1"], ["p2"]],
        [["p1"], ["p3"], ["p2"]],
        [["p2"], ["p3"], ["p1"]],
        [["p3"], ["p2"], ["p1"]],
    ]
    now = 0.0
    for order in orders:
        room = holding(room, "p1", "p2", "p3")
        room = side.go(room, "p1", now)
        now += side.COUNTDOWN_SECONDS
        room = side.tick(room, now, "lobby", KEY, SEED)
        room = side.result(room, KEY, order, now, names)
        now += side.RESULTS_SECONDS
        room = side.tick(room, now, "lobby", KEY, SEED)
    # p1: 2+1+0+2+2 = 7, p2: 1+2+2+0+1 = 6, p3: 0+0+1+1+0 = 2
    assert room["table"] == {"Linus": 1}
    assert room["match"] == side.new_match()


def test_the_phones_never_see_the_rounds_key():
    room = running("p1", "p2")
    players = {"p1": {"name": "Linus"}, "p2": {"name": "Hedvig"}}
    assert "key" not in side.view(room, players, for_the_screen=False)["round"]
    assert side.view(room, players, for_the_screen=True)["round"]["key"] == KEY


# --- over HTTP, beside a game -------------------------------------------------


@pytest.fixture
def table(tmp_path):
    table = Table(tmp_path)
    yield table
    table.close()


def side_events(subscriber):
    return [json.loads(data) for event, data in everything_sent_to(subscriber) if event == live_game.SIDE_EVENT]


def test_a_whole_round_over_http_leaves_secret_santa_untouched(table, tmp_path):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    state_before, version_before = json.dumps(table.state, sort_keys=True), table.live.version()
    big_screen = table.live.subscribe(live_game.PUBLIC)
    everything_sent_to(big_screen)

    for player_id in (ada, bo, cy):
        table.must(tokens[player_id], "side/join")
    for player_id in (ada, bo):
        table.must(tokens[player_id], "side/hold", down=True, rtt=30)
    answer = table.must(tokens[cy], "side/go")
    assert answer["side"]["phase"] == side.COUNTDOWN and "key" not in json.dumps(answer)

    table.clock.advance(side.COUNTDOWN_SECONDS)
    table.live.side.tick()
    screen_saw = side_events(big_screen)[-1]
    assert screen_saw["phase"] == side.RUNNING and screen_saw["round"]["players"] == [ada, bo]
    assert screen_saw["median_rtt"] == 30

    table.must(tokens[ada], "side/input", turn=-1, seq=1)
    assert side_events(big_screen) == [{"kind": "input", "player": ada, "turn": -1.0, "seq": 1}]

    status, _ = table.request("POST", "/api/side/result", {"key": "guess", "order": [[ada], [bo]]})
    assert status == 400
    status, _ = table.request("POST", "/api/side/result", {"key": screen_saw["round"]["key"], "order": [[ada], [bo]]})
    assert status == 200
    assert table.live.side.side["last_result"]["points"] == {ada: 0, bo: 1}

    assert json.dumps(table.state, sort_keys=True) == state_before and table.live.version() == version_before


def test_a_tilted_phone_sends_an_aim_which_reaches_the_big_screen_as_it_is(table):
    tokens = seated(table, 2)
    ada, _ = tokens
    table.must(tokens[ada], "side/join")
    big_screen = table.live.subscribe(live_game.PUBLIC)
    everything_sent_to(big_screen)
    table.must(tokens[ada], "side/input", aim=-1.5, seq=2)
    table.must(tokens[ada], "side/input", aim=7.0, seq=3)  # a full circle and a bit is the same direction
    sent = side_events(big_screen)
    assert sent[0] == {"kind": "input", "player": ada, "aim": -1.5, "seq": 2}
    assert abs(sent[1]["aim"] - (7.0 - 2 * 3.141592653589793)) < 1e-9 and "turn" not in sent[1]
    for nonsense in ("left", True, [1]):
        status, _ = table.play(tokens[ada], "side/input", aim=nonsense, seq=4)
        assert status == 400


def test_steering_is_refused_from_someone_who_has_not_opened_sidospelet(table):
    tokens = seated(table, 2)
    ada, _ = tokens
    status, _ = table.play(tokens[ada], "side/input", turn=1, seq=1)
    assert status == 400


def test_starting_secret_santa_sends_everyone_back_to_the_gifts(table):
    tokens = seated(table, 2)
    ada, bo = tokens
    table.must(tokens[ada], "side/join")
    table.must(tokens[ada], "start")
    table.live.side.tick()
    assert not table.live.side.side["open"]
    status, _ = table.play(tokens[bo], "side/join")
    assert status == 400


def test_the_evenings_table_survives_a_restart(tmp_path):
    first = live_game.LiveGame({}, tmp_path / "photos", data_folder=tmp_path / "data")
    first.side.side["table"] = {"Linus": 2}
    first.side._save_scores()
    again = live_game.LiveGame({}, tmp_path / "photos", data_folder=tmp_path / "data")
    assert again.side.side["table"] == {"Linus": 2}


# --- tilt over https, beside the http game ------------------------------------------


def test_round_trips_over_https_are_shown_apart_from_those_over_http():
    room = opened_by("p1", "p2", "p3")
    room = side.hold(room, "p1", True, rtt=40)
    room = side.hold(room, "p2", True, rtt=20, secure=True)
    room = side.hold(room, "p3", True, rtt=24, secure=True)
    shown = side.view(room, {}, for_the_screen=True)
    assert shown["median_rtt"] == 40 and shown["median_rtt_https"] == 24


@pytest.fixture
def https(table, tmp_path):
    """An https listener on the same game as the table's http one, with a certificate only this test trusts."""
    if shutil.which("openssl") is None:
        pytest.skip("openssl is not installed")
    certificate = server.certificate_for(tmp_path / "https", "127.0.0.1")
    listener = server.make_https_server(table.live, HOST_KEY, certificate, address="127.0.0.1", port=0)
    threading.Thread(target=listener.serve_forever, daemon=True).start()
    trusting = ssl.create_default_context(cafile=str(certificate[0]))
    connection = http.client.HTTPSConnection("127.0.0.1", listener.server_address[1], context=trusting, timeout=5)
    yield connection
    connection.close()
    listener.shutdown()
    listener.server_close()


def over(connection, method, path, body=None, token=None):
    """One request on a connection that stays open, as the tilt controller sends them."""
    headers = {"Content-Type": "application/json", **({"X-Token": token} if token else {})}
    connection.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
    response = connection.getresponse()
    return response.status, response.read(), response


def test_a_phone_on_https_and_a_phone_on_http_play_the_same_round(table, https):
    tokens = seated(table, 2)
    ada, bo = tokens
    big_screen = table.live.subscribe(live_game.PUBLIC)

    status, page, _ = over(https, "GET", "/sidospel")
    assert status == 200 and "Slå på lutningen" in page.decode()
    table.must(tokens[ada], "side/join")
    table.must(tokens[ada], "side/hold", down=True, rtt=30)
    for move, body in (("join", {}), ("hold", {"down": True, "rtt": 22})):
        status, _, response = over(https, "POST", f"/api/side/{move}", body, tokens[bo])
        assert status == 200 and response.version == 11 and not response.will_close  # one connection throughout
    table.must(tokens[ada], "side/go")
    table.clock.advance(side.COUNTDOWN_SECONDS)
    table.live.side.tick()
    everything_sent_to(big_screen)

    status, _, _ = over(https, "POST", "/api/side/input", {"turn": 0.37, "seq": 5}, tokens[bo])
    assert status == 200
    table.must(tokens[ada], "side/input", turn=-1, seq=1)
    assert side_events(big_screen) == [
        {"kind": "input", "player": bo, "turn": 0.37, "seq": 5},
        {"kind": "input", "player": ada, "turn": -1.0, "seq": 1},
    ]
    shown = table.live.side.view_for_phone()
    assert shown["round"]["players"] == [ada, bo]
    assert shown["median_rtt"] == 30 and shown["median_rtt_https"] == 22


def test_the_https_stream_ends_its_connection_since_it_has_no_length(table, https):
    tokens = seated(table, 1)
    (ada,) = tokens
    https.request("GET", f"/events?token={tokens[ada]}")
    response = https.getresponse()
    assert response.status == 200 and response.getheader("Connection") == "close"


def test_without_https_there_is_no_tilt_and_the_http_game_is_as_before(table, tmp_path, monkeypatch):
    tokens = seated(table, 1)
    (ada,) = tokens
    assert table.must(tokens[ada], "side/join")["tilt_url"] is None
    assert server.open_https(table.live, HOST_KEY, tmp_path / "off", "127.0.0.1", port=0, enabled=False) is None
    monkeypatch.setattr(server.shutil, "which", lambda name: None)
    assert server.open_https(table.live, HOST_KEY, tmp_path / "no-openssl", "127.0.0.1", port=0) is None
    assert not (tmp_path / "no-openssl").exists()


def test_luta_leads_to_the_https_listener_when_it_is_on(tmp_path):
    if shutil.which("openssl") is None:
        pytest.skip("openssl is not installed")
    live = live_game.LiveGame({}, tmp_path / "photos")
    opened = server.open_https(live, HOST_KEY, tmp_path / "https", "127.0.0.1", port=0)
    assert opened is not None
    listener, tilt_url = opened
    try:
        assert tilt_url.startswith("https://127.0.0.1:") and tilt_url.endswith("/sidospel")
        assert server.certificate_for(tmp_path / "https", "127.0.0.1") is not None  # made once, then reused
        assert len(list((tmp_path / "https").glob("cert-*.pem"))) == 1
    finally:
        listener.shutdown()
        listener.server_close()


# --- the pens, run in node ------------------------------------------------------

SIM_CHECKS = r"""
const sim = require(process.argv[2]);
const results = {};

// Straight ahead, everyone reaches an edge; the round ends with a full order.
let round = sim.newRound(['a', 'b', 'c'], 42);
for (let i = 0; i < 120 * 30 && !round.over; i++) sim.tick(round, {});
results.straight = { over: round.over, everyone: round.out.flat().sort() };

// The same seed plays the same round.
const again = sim.newRound(['a', 'b', 'c'], 42);
for (let i = 0; i < 120 * 30 && !again.over; i++) sim.tick(again, {});
results.sameSeed = JSON.stringify(again.out) === JSON.stringify(round.out);

// A pen turning in a circle runs into its own ink in the end.
round = sim.newRound(['a', 'b'], 1);
round.pens[0].x = 1100; round.pens[0].y = 450;   // both circle, far apart, so neither ends the round early
round.pens[1].x = 400; round.pens[1].y = 450;
let tAtOut = null;
for (let i = 0; i < 120 * 30; i++) {
  const out = sim.tick(round, { a: 1, b: 1 });
  if (out.includes('a')) { tAtOut = round.t; break; }
}
results.circleOut = tAtOut;

// Nothing inks during the first second and a half.
round = sim.newRound(['a', 'b'], 3);
for (let i = 0; i < 120; i++) sim.tick(round, {});
results.inkEarly = Array.from(round.inkOwner).some(owner => owner >= 0);

// A pen given an aim turns towards it, no faster than a full turn, and then holds that heading.
round = sim.newRound(['a', 'b'], 5);
round.pens[0].x = 800; round.pens[0].y = 450; round.pens[0].angle = 0;   // heading right
round.pens[1].x = 200; round.pens[1].y = 200; round.pens[1].angle = 0;
sim.tick(round, { a: { aim: Math.PI / 2 } });                            // aim down the screen
results.aimFirstStep = round.pens[0].angle;
for (let i = 0; i < 120; i++) sim.tick(round, { a: { aim: Math.PI / 2 } });
results.aimAfterASecond = round.pens[0].angle;

console.log(JSON.stringify(results));
"""


def test_the_pens_crash_into_edges_and_ink_and_a_seed_replays_a_round(tmp_path):
    import pathlib
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    sim = pathlib.Path(__file__).parent.parent / "static" / "side-sim.js"
    script = tmp_path / "checks.js"
    script.write_text(SIM_CHECKS)
    ran = subprocess.run([node, str(script), str(sim)], capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0, ran.stderr
    results = json.loads(ran.stdout)
    assert results["straight"] == {"over": True, "everyone": ["a", "b", "c"]}
    assert results["sameSeed"]
    assert results["circleOut"] is not None and results["circleOut"] > 1.5
    assert results["inkEarly"] is False
    full_turn_in_one_step = 2.6 / 120
    assert abs(results["aimFirstStep"] - full_turn_in_one_step) < 1e-9
    assert abs(results["aimAfterASecond"] - 3.141592653589793 / 2) < 0.01
