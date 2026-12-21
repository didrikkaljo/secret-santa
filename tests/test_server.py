"""The whole game over real HTTP: fake players, a real server, a clock the test controls."""

from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

import server
from game import duel, powers, quick, settings
from game import live as live_game
from tests.helpers import BANKS, NAMES, TurnsInArrivalOrder, assert_line_is_consistent

HOST_KEY = "test-host-key"
A_PHOTO = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff not really a photo").decode()


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Table:
    """A running server plus the shortcuts a test needs to play at it."""

    def __init__(self, tmp_path) -> None:
        self.clock = Clock()
        self.live = live_game.LiveGame(
            BANKS, tmp_path / "photos", clock=self.clock, rng=TurnsInArrivalOrder(7), result_pause=6.0
        )
        self.server = server.make_server(self.live, HOST_KEY, address="127.0.0.1", port=0)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def request(self, method, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")

    def play(self, token, move, **body):
        return self.request("POST", f"/api/{move}", body, {"X-Token": token})

    def must(self, token, move, **body):
        status, answer = self.play(token, move, **body)
        assert status == 200, answer
        return answer

    def host(self, action, **body):
        status, answer = self.request("POST", f"/api/host/{action}", body, {"X-Host-Key": HOST_KEY})
        assert status == 200, answer
        return answer

    def join(self, name):
        status, answer = self.request("POST", "/api/join", {"name": name, "selfie": A_PHOTO})
        assert status == 200, answer
        return answer["token"]

    def first_event(self, query=""):
        """Opens a stream, reads the view it is given at once, and hangs up."""
        with urllib.request.urlopen(self.base + "/events" + query, timeout=5) as stream:
            while True:
                line = stream.readline().decode()
                if line.startswith("data:"):
                    return json.loads(line.removeprefix("data:"))

    def pass_time(self, seconds):
        """Moves the clock and lets the referee make every move that is now due.

        The referee looks once before time passes, as the real one does five times a second,
        so a pause is counted from the moment the situation arose.
        """
        self.live.tick()
        self.clock.advance(seconds)
        for _ in range(4):
            self.live.tick()

    @property
    def state(self):
        return self.live.state

    def start_steal(self, token, gift, kind):
        """The stealer starts it on their phone; the host enters the category the defender says."""
        self.must(token, "steal", gift=gift)
        category = duel.MATHS if kind == duel.QUIZ else kind
        self.host("choose_category", to=category)

    def host_starts_the_duel_after_the_takeover(self):
        self.pass_time(10)
        self.host("start_duel")


@pytest.fixture
def table(tmp_path):
    table = Table(tmp_path)
    yield table
    table.close()


def hand_out(table, player_id, kind):
    """The deal at the start is random, so a test that needs one power gives it straight to its player."""
    with table.live.lock:
        table.live.state["players"][player_id]["power"] = {"kind": kind, "used": False}


def seated(table, count):
    """Joins `count` players and returns {player_id: token} in join order."""
    tokens = {}
    for name in NAMES[:count]:
        token = table.join(name)
        tokens[table.live.player_for(token)] = token
    table.tokens = tokens
    return tokens


def test_a_full_game_with_both_kinds_of_duel(table):
    tokens = seated(table, 6)
    ada, bo, cy, di, ed, fay = tokens
    table.host("start")

    # Picks: Ada and Bo unwrap. A photo is saved and served back.
    table.must(tokens[ada], "unwrap", photo=A_PHOTO)
    table.must(tokens[bo], "unwrap", photo=A_PHOTO)
    photo_name = table.state["gifts"]["1"]["photo"]
    with urllib.request.urlopen(f"{table.base}/photos/{photo_name}") as photo:
        assert photo.read().startswith(b"\xff\xd8\xff")

    # Out of turn is refused with the rule's own words.
    status, answer = table.play(tokens[di], "unwrap", photo=A_PHOTO)
    assert status == 400 and "inte din tur" in answer["error"]

    # A no-gift steal on Cy's own turn, settled by a quiz duel that Cy wins 2-0.
    table.start_steal(tokens[cy], 1, duel.QUIZ)
    table.host_starts_the_duel_after_the_takeover()
    table.host("award_round", player=cy)
    table.host("next_round")
    table.host("award_round", player=cy)
    assert table.state["steal"]["duel"]["winner"] == cy
    table.pass_time(6)  # the result stays up, then the gifts move
    assert table.state["steal"] is None
    assert table.state["gifts"]["1"]["holder"] == cy
    assert table.state["line"][0] == ada  # Ada took Cy's place in line and is up
    table.must(tokens[ada], "unwrap", photo=A_PHOTO)
    for player in (di, ed, fay):
        table.must(tokens[player], "unwrap", photo=A_PHOTO)
    assert table.state["line"] == []

    # A stage duel: Di goes for gift 2 (Bo's). The room raises hands and the host enters Bo, the defender.
    table.start_steal(tokens[di], 2, duel.STAGE)
    table.host_starts_the_duel_after_the_takeover()
    assert table.state["steal"]["duel"]["status"] == duel.RUNNING
    assert table.first_event()["steal"]["duel"]["task"]["title"]
    table.host("declare_winner", player=bo)
    assert table.state["steal"]["duel"]["winner"] == bo
    table.pass_time(6)
    assert table.state["gifts"]["2"]["holder"] == bo
    assert table.state["players"][di]["steal_attempts_left"] == 1

    # A won stage duel: Ed takes gift 1 from Cy on a show of hands. Last call came by itself.
    assert table.state["phase"] == "last_call"
    table.start_steal(tokens[ed], 1, duel.STAGE)
    table.host_starts_the_duel_after_the_takeover()
    table.host("declare_winner", player=ed)
    table.pass_time(6)
    assert table.state["gifts"]["1"]["holder"] == ed
    assert table.state["gifts"]["5"]["holder"] == cy  # Ed's old gift went to Cy

    table.host("end")
    assert table.state["phase"] == "ended"
    assert_line_is_consistent(table.state)
    final = {gift["number"]: gift["holder"] for gift in table.state["gifts"].values()}
    assert final == {1: ed, 2: bo, 3: ada, 4: di, 5: cy, 6: fay}


def test_a_stream_gives_the_full_view_at_once_so_a_returning_phone_needs_no_catch_up(table):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    table.host("start")
    table.must(tokens[ada], "unwrap", photo=A_PHOTO)

    for _ in range(2):  # dropping and reopening the stream changes nothing
        view = table.first_event(f"?token={tokens[bo]}")
        assert view["you"]["id"] == bo
        assert view["turn"] == bo and view["line"] == [bo, cy] and [gift["number"] for gift in view["gifts"]] == [1]
    assert "you" not in table.first_event()  # the big screen is nobody
    assert table.state["players"][bo]["number"] == 2


def test_players_cannot_see_the_challenge_before_the_duel_or_reach_the_banks(table):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    table.host("start")
    table.must(tokens[ada], "unwrap", photo=A_PHOTO)
    table.start_steal(tokens[bo], 1, duel.STAGE)
    task = table.state["steal"]["duel"]["task"]

    for query in ("", f"?token={tokens[cy]}", f"?token={tokens[bo]}"):
        view = table.first_event(query)
        seen = json.dumps(view)
        assert task["title"] not in seen and task["text"] not in seen and view["steal"]["duel"] is None

    host_sees = table.first_event(f"?host_key={HOST_KEY}")
    assert host_sees["state"]["steal"]["duel"]["task"] == task

    assert table.request("GET", "/api/host/banks")[0] == 401
    assert table.request("GET", "/api/host/banks?host_key=wrong")[0] == 401
    assert table.request("GET", f"/api/host/banks?host_key={HOST_KEY}")[1]["animals"] == BANKS["animals"]
    for path in ("/static/../game/banks/tasks.json", "/game/banks/tasks.json", "/static/%2e%2e/server.py"):
        assert table.request("GET", path)[0] == 404


def test_a_cheat_sheet_strikes_out_two_wrong_options_on_its_users_phone_and_nowhere_else(table):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    table.must(tokens[cy], "start")
    for player in tokens:
        table.must(tokens[player], "unwrap", photo=A_PHOTO)
    hand_out(table, bo, powers.CHEAT_SHEET)
    table.must(tokens[bo], "steal", gift=1)
    table.pass_time(10)
    table.must(tokens[ada], "pick_duel", category="trivia")

    table.must(tokens[bo], "power", kind=powers.CHEAT_SHEET)

    right = table.state["steal"]["duel"]["round"]["answer"]
    on_bos_phone = table.first_event(f"?token={tokens[bo]}")
    struck = on_bos_phone["you"]["struck_out"]
    options = on_bos_phone["steal"]["duel"]["round"]["options"]
    assert len(struck) == 2 and right not in struck and set(struck) <= set(options)
    for other_phone in (f"?token={tokens[ada]}", f"?token={tokens[cy]}", ""):
        view = table.first_event(other_phone)
        assert view.get("you", {}).get("struck_out", []) == []
        assert "struck_out" not in json.dumps(view["steal"])
        assert view["steal"]["duel"]["round"]["cheated"] == [bo]  # that it was used is announced, not what it struck

    status, answer = table.play(tokens[bo], "power", kind=powers.CHEAT_SHEET)
    assert status == 400 and "redan använt" in answer["error"]


def everything_sent_to(subscriber):
    sent = []
    while not subscriber.events.empty():
        sent.append(subscriber.events.get_nowait())
    return sent


def test_a_reaction_reaches_only_the_big_screen_changes_nothing_and_a_flood_is_dropped(table):
    tokens = seated(table, 2)
    ada, bo = tokens
    big_screen = table.live.subscribe(live_game.PUBLIC)
    bos_phone = table.live.subscribe(live_game.PLAYER, bo)
    everything_sent_to(big_screen), everything_sent_to(bos_phone)
    version_before = table.live.version()

    table.must(tokens[ada], "react", emoji="😂")
    table.must(tokens[ada], "react", emoji="🔥")  # within half a second of the last one
    table.clock.advance(0.5)
    table.must(tokens[ada], "react", emoji="👏")

    thrown = [json.loads(data) for event, data in everything_sent_to(big_screen)]
    assert thrown == [{"player": ada, "emoji": "😂"}, {"player": ada, "emoji": "👏"}]
    assert everything_sent_to(bos_phone) == [] and table.live.version() == version_before
    status, answer = table.play(tokens[ada], "react", emoji="🍆")
    assert status == 400 and "reaktionen" in answer["error"]
    assert table.play("not-a-token", "react", emoji="😂")[0] == 401


def test_a_watcher_bets_from_the_phone_and_only_their_own_phone_says_on_whom(table):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    table.must(tokens[cy], "start")
    for player in tokens:
        table.must(tokens[player], "unwrap", photo=A_PHOTO)
    table.must(tokens[bo], "steal", gift=1)

    table.must(tokens[cy], "bet", **{"for": bo})

    assert table.first_event(f"?token={tokens[cy]}")["you"]["bet"] == bo
    for other_phone in (f"?token={tokens[ada]}", ""):
        shown = table.first_event(other_phone)["steal"]
        assert shown["betted"] == [cy] and shown["bets"] is None
    status, answer = table.play(tokens[ada], "bet", **{"for": ada})
    assert status == 400 and "egen duell" in answer["error"]


def test_host_routes_need_the_key_and_player_routes_need_a_token(table):
    seated(table, 2)
    assert table.request("POST", "/api/host/start", {})[0] == 401
    assert table.request("POST", "/api/host/start", {}, {"X-Host-Key": "wrong"})[0] == 401
    assert table.play("made-up-token", "steal", gift=1)[0] == 401
    assert table.request("GET", "/events?token=made-up-token")[0] == 401
    assert table.state["phase"] == "lobby"


def test_rejoining_by_code_moves_the_player_to_the_new_phone(table):
    tokens = seated(table, 2)
    ada, bo = tokens
    table.host("start")
    code = table.host("rejoin_code", player=ada)["code"]

    status, answer = table.request("POST", "/api/rejoin", {"code": code})
    assert status == 200
    new_token = answer["token"]
    assert table.request("GET", f"/api/me?token={new_token}")[1] == {"player": ada}
    assert table.request("GET", f"/api/me?token={tokens[ada]}")[0] == 401  # the old phone is out
    assert table.request("POST", "/api/rejoin", {"code": code})[0] == 400  # one use
    table.must(new_token, "unwrap", photo=A_PHOTO)  # same player, same turn
    assert table.state["gifts"]["1"]["holder"] == ada


def test_a_taken_name_points_to_the_host_and_creates_nobody(table):
    seated(table, 2)
    status, answer = table.request("POST", "/api/join", {"name": "ada", "selfie": A_PHOTO})
    assert status == 400 and "kod för att komma in" in answer["error"]
    status, answer = table.request("POST", "/api/join", {"name": "Zed"})
    assert status == 400 and "selfie" in answer["error"]
    assert len(table.state["players"]) == 2
    assert len(list((table.live.photos_folder).iterdir())) == 2  # no photo kept for a refused join


def test_a_removed_player_is_logged_out_and_the_host_sees_who_is_connected(table):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    stream = urllib.request.urlopen(f"{table.base}/events?token={tokens[cy]}", timeout=5)
    try:
        deadline = time.time() + 2
        while cy not in table.live.connected_player_ids() and time.time() < deadline:
            time.sleep(0.01)
        assert table.first_event(f"?host_key={HOST_KEY}")["connected"] == [cy]
        table.host("remove_player", player=cy)
        assert "event: gone" in stream.read().decode()  # the stream is ended by the server
    finally:
        stream.close()
    assert table.play(tokens[cy], "steal", gift=1)[0] == 401
    assert table.live.connected_player_ids() == set()


def test_the_phone_page_is_served(table):
    with urllib.request.urlopen(table.base + "/") as page:
        assert page.url.endswith("/play") and b"Secret Santa" in page.read()


def test_only_the_defender_picks_and_only_after_the_takeover(table):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    table.must(tokens[cy], "start")
    for player in tokens:
        table.must(tokens[player], "unwrap", photo=A_PHOTO)
    table.must(tokens[bo], "steal", gift=1)
    status, answer = table.play(tokens[ada], "pick_duel", category="trivia")
    assert status == 400 and "animationen" in answer["error"]
    table.pass_time(10)
    status, answer = table.play(tokens[bo], "pick_duel", category="trivia")
    assert status == 400 and "försvararen" in answer["error"]
    status, answer = table.play(tokens[ada], "pick_duel", category="karaoke")
    assert status == 400
    table.must(tokens[ada], "pick_duel", category="trivia")
    assert table.state["steal"]["duel"]["round"]["number"] == 1


def test_the_referee_closes_a_round_nobody_answers_in_time_and_the_screens_can_count_down(table):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    table.must(tokens[cy], "start")
    for player in tokens:
        table.must(tokens[player], "unwrap", photo=A_PHOTO)
    table.must(tokens[bo], "steal", gift=1)
    table.pass_time(10)
    table.must(tokens[ada], "pick_duel", category="trivia")
    shown = table.first_event()
    assert shown["steal"]["duel"]["round"]["answer_by"] - shown["now"] == settings.DEFAULTS["duel_answer_seconds"]
    right = table.state["steal"]["duel"]["round"]["answer"]
    table.must(tokens[bo], "answer", value=right)
    table.pass_time(settings.DEFAULTS["duel_answer_seconds"])
    closed = table.first_event()["steal"]["duel"]["round"]
    assert closed["out_of_time"] and closed["winner"] == bo and closed["answers"] == {bo: right}
    status, answer = table.play(tokens[ada], "answer", value=right)
    assert status == 400


def test_a_whole_game_runs_from_the_phones_without_a_host(table):
    tokens = seated(table, 4)
    ada, bo, cy, di = tokens
    table.must(tokens[di], "start")
    for player in tokens:
        table.must(tokens[player], "unwrap", photo=A_PHOTO)
    assert table.state["phase"] == "last_call"

    # Trivia on the phones: the answer and the other duelist's choice stay hidden until both have answered.
    # Cy answers from the room: it decides nothing, and stays hidden too.
    table.must(tokens[bo], "steal", gift=1)
    table.pass_time(10)
    table.must(tokens[ada], "pick_duel", category="trivia")
    for _ in range(2):
        right = table.state["steal"]["duel"]["round"]["answer"]
        asked = table.first_event(f"?token={tokens[cy]}")["steal"]["duel"]["round"]
        assert right in asked["options"] and len(asked["options"]) == 4 and asked["answer"] is None
        wrong = next(option for option in asked["options"] if option != right)
        table.must(tokens[bo], "answer", value=right)
        table.must(tokens[cy], "answer", value=right)
        hidden = table.first_event()["steal"]["duel"]["round"]
        assert hidden["answered"] == [bo] and hidden["answers"] is None and hidden["is_open"]
        assert hidden["crowd_answered"] == [cy] and hidden["crowd"] is None
        table.clock.advance(1)
        table.must(tokens[ada], "answer", value=wrong)
        shown = table.first_event()["steal"]["duel"]["round"]
        assert shown["winner"] == bo and shown["answers"] == {bo: right, ada: wrong}
        assert shown["crowd"] == {cy: right} and shown["crowd_right"] == [cy]
        if table.state["steal"]["duel"]["status"] == duel.RUNNING:
            table.must(tokens[di], "next_round")  # anyone can move the duel on
    assert table.state["steal"]["duel"]["winner"] == bo
    table.pass_time(6)
    assert table.state["gifts"]["1"]["holder"] == bo and table.state["gifts"]["2"]["holder"] == ada

    # Reaction: a false start loses the round, the faster tap takes it.
    table.must(tokens[cy], "steal", gift=4)
    table.pass_time(10)
    table.must(tokens[di], "pick_duel", category="reaction")
    assert table.first_event()["steal"]["duel"]["round"]["wait_ms"] >= 1000
    table.must(tokens[cy], "answer", value=None)
    table.must(tokens[di], "answer", value=420)
    table.must(tokens[cy], "next_round")
    table.must(tokens[cy], "answer", value=250)
    table.must(tokens[di], "answer", value=40)  # faster than a human: a false start
    table.must(tokens[cy], "next_round")
    table.must(tokens[cy], "answer", value=300)
    table.must(tokens[di], "answer", value=290)
    assert table.state["steal"]["duel"]["winner"] == di and table.state["steal"]["duel"]["score"] == {di: 2, cy: 1}
    table.pass_time(6)

    # Rock-paper-scissors: a draw is replayed and does not count.
    table.must(tokens[di], "steal", gift=2)
    table.pass_time(10)
    table.must(tokens[ada], "pick_duel", category="rps")
    table.must(tokens[di], "answer", value="sten")
    table.must(tokens[ada], "answer", value="sten")
    assert table.state["steal"]["duel"]["rounds_played"] == 0
    for _ in range(2):
        table.must(tokens[ada], "next_round")
        table.must(tokens[di], "answer", value="sten")
        table.must(tokens[ada], "answer", value="sax")
    assert table.state["steal"]["duel"]["winner"] == di
    table.pass_time(6)
    assert table.state["gifts"]["2"]["holder"] == di

    # 50/50: the two others vote, and their votes stay hidden until both have voted.
    table.must(tokens[ada], "steal", gift=1)
    table.pass_time(10)
    table.must(tokens[bo], "pick_duel", category="fifty_fifty")
    status, answer = table.play(tokens[ada], "vote", **{"for": ada})
    assert status == 400 and "röstar inte" in answer["error"]
    table.must(tokens[cy], "vote", **{"for": ada})
    assert table.first_event()["steal"]["duel"]["round"]["votes"] is None
    table.must(tokens[di], "vote", **{"for": ada})
    assert table.first_event()["steal"]["duel"]["round"]["votes"] == {cy: ada, di: ada}
    table.must(tokens[cy], "next_round")
    table.must(tokens[cy], "vote", **{"for": bo})
    table.must(tokens[cy], "count_votes")  # Di put the phone away; the votes so far decide
    table.must(tokens[cy], "next_round")
    table.must(tokens[cy], "vote", **{"for": bo})
    table.must(tokens[di], "vote", **{"for": ada})
    assert table.state["steal"]["duel"]["winner"] == bo  # 1-1 and a level vote: a draw goes to the defender
    table.pass_time(6)

    # The stage: one vote, and a level vote goes to the defender.
    table.must(tokens[bo], "steal", gift=2)
    table.pass_time(10)
    table.must(tokens[di], "pick_duel", category="stage")
    assert table.first_event()["steal"]["duel"]["task"]["title"]
    table.must(tokens[ada], "vote", **{"for": bo})
    table.must(tokens[cy], "vote", **{"for": bo})
    assert table.state["steal"]["duel"]["winner"] == bo
    table.pass_time(6)
    assert table.state["gifts"]["2"]["holder"] == bo
    assert table.state["gifts"]["2"]["times_stolen"] == 2

    # Gift 2 has been stolen twice and is locked. Then everyone says they are done, and the game ends.
    status, answer = table.play(tokens[ada], "steal", gift=2)
    assert status == 400 and "låst" in answer["error"]
    for player in tokens:
        if table.state["players"][player]["steal_attempts_left"]:
            table.must(tokens[player], "done_stealing")
    assert table.state["phase"] == "ended"
    assert_line_is_consistent(table.state)


def test_unknown_moves_are_refused(table):
    tokens = seated(table, 2)
    status, answer = table.play(next(iter(tokens.values())), "decide", winner="me")
    assert status == 400 and "Okänt drag" in answer["error"]


def test_the_host_runs_a_guesstimate_and_a_fifty_fifty_duel_over_http(table):
    tokens = seated(table, 4)
    ada, bo, cy, di = tokens
    table.host("start")
    for player in tokens:
        table.must(tokens[player], "unwrap", photo=A_PHOTO)

    # Nothing about the duel is public until the host starts it. Then the question is, and the answer is not.
    table.must(tokens[bo], "steal", gift=1)
    assert table.first_event(f"?token={tokens[cy]}")["steal"]["category_chosen"] is False
    status, answer = table.request("POST", "/api/host/start_duel", {}, {"X-Host-Key": HOST_KEY})
    assert status == 400 and "duell försvararen" in answer["error"]
    table.host("choose_category", to="guesstimate")
    assert table.first_event()["steal"]["duel"] is None
    table.host_starts_the_duel_after_the_takeover()
    right = table.state["steal"]["duel"]["round"]["answer"]
    asked = table.first_event(f"?token={tokens[ada]}")["steal"]["duel"]["round"]
    assert asked["question"] and asked["unit"] and asked["answer"] is None

    # Guesstimate: the host says Bo was closest, twice. The answer and the score show at once.
    table.host("award_round", player=bo)
    judged = table.first_event()["steal"]["duel"]
    assert judged["round"]["answer"] == right and judged["score"] == {bo: 1}
    table.pass_time(60)  # no clock moves the duel on: the next question waits for the host
    assert table.state["steal"]["duel"]["round"]["number"] == 1
    # The second round goes by typed guesses. Bo is closest and wins the duel, and the big screen counts up first.
    table.host("next_round")
    right = table.state["steal"]["duel"]["round"]["answer"]
    status, answer = table.request(
        "POST", "/api/host/award_closest_guess", {"guesses": {bo: "many"}}, {"X-Host-Key": HOST_KEY}
    )
    assert status == 400 and "en gissning för var" in answer["error"]
    table.host("award_closest_guess", guesses={bo: right + 1, ada: right + 2})
    counted = table.first_event()["steal"]["duel"]
    assert counted["winner"] == bo and counted["round"]["guesses"] == {bo: right + 1, ada: right + 2}
    count_up_seconds = counted["round"]["count_up"]["ends_at"] - counted["round"]["count_up"]["starts_at"]
    table.pass_time(count_up_seconds - 0.5)
    table.pass_time(6)  # the result pause starts only when the count-up is over
    assert table.state["steal"] is not None and table.state["gifts"]["1"]["holder"] == ada
    table.pass_time(6)
    assert table.state["gifts"]["1"]["holder"] == bo and table.state["gifts"]["2"]["holder"] == ada

    # 50/50: a tie, then two for the defender.
    table.start_steal(tokens[cy], 4, duel.FIFTY_FIFTY)
    table.host_starts_the_duel_after_the_takeover()
    statement = table.state["steal"]["duel"]["round"]["question"]
    assert table.first_event()["steal"]["duel"]["round"]["question"] == statement
    table.host("award_round")  # a tie
    table.host("next_round")
    table.host("award_round", player=di)
    table.host("next_round")
    table.host("award_round", player=di)
    assert table.state["steal"]["duel"]["winner"] == di
    table.pass_time(6)
    assert table.state["gifts"]["4"]["holder"] == di and table.state["players"][cy]["steal_attempts_left"] == 1


def test_a_player_can_join_as_a_christmas_figure_instead_of_a_selfie(table):
    status, answer = table.request("POST", "/api/join", {"name": "Ada", "figure": "rudolf"})
    assert status == 200, answer
    ada = table.live.player_for(answer["token"])
    face = table.first_event()["players"][0]["selfie"]
    assert table.state["players"][ada]["selfie"] == face == "figure-rudolf.svg"
    with urllib.request.urlopen(table.base + "/photos/" + face, timeout=5) as served:
        assert served.headers["Content-Type"] == "image/svg+xml" and b"<svg" in served.read()
    status, answer = table.request("POST", "/api/join", {"name": "Bo", "figure": "../../server"})
    assert status == 400 and "julfiguren" in answer["error"]
    status, answer = table.request("POST", "/api/join", {"name": "Bo"})
    assert status == 400 and "selfie" in answer["error"]


def test_everyone_answers_a_quick_question_on_their_phones_after_the_second_duel(table):
    tokens = seated(table, 3)
    ada, bo, cy = tokens
    table.host("start")
    for player in (ada, bo, cy):
        table.must(tokens[player], "unwrap", photo=A_PHOTO)
    for stealer in (bo, cy):
        table.must(tokens[stealer], "steal", gift=1)
        table.host("declare_winner", player=ada)
        table.pass_time(6)
    table.pass_time(6)  # the room sees where the gift went, then the question comes
    asked = table.first_event()["quick"]
    assert asked["is_open"] and asked["answer"] is None and len(asked["options"]) == 4

    status, answer = table.play(tokens[cy], "steal", gift=2)
    assert status == 400 and "snabbfråga" in answer["error"]

    right = table.state["quick"]["answer"]
    wrong = next(option for option in asked["options"] if option != right)
    table.must(tokens[bo], "quick_answer", value=right)
    table.must(tokens[ada], "quick_answer", value=right)
    table.must(tokens[cy], "quick_answer", value=wrong)
    closed = table.first_event(f"?token={tokens[cy]}")["quick"]
    assert not closed["is_open"] and closed["answer"] == right
    assert closed["right"] == sorted([ada, bo]) and closed["first"] == bo
    assert closed["answers"][cy] == wrong
    assert table.first_event()["style"]["points"][bo] == 2
    assert quick.DUELS_BETWEEN == 2
