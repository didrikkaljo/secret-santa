"""The big screen fits its window in every phase: nothing reaches past the edge or is cut off by its box.

A real browser has to lay the page out, so this drives headless Chrome against a real server, with six players whose
names and facts are as long as the real ones get. `static/fitcheck.js` does the looking. Without Chrome on the machine
the test is skipped. Run it alone with `uv run pytest tests/test_screen_fits.py`.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from game import duel, personas
from tests.test_server import Table

CHROME_PLACES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
]
CHROME = next((path for path in CHROME_PLACES if path and Path(path).is_file()), None)
pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Chrome to lay out the page")

# The page is sized in vh, so a window only breaks it by its shape: a TV (16:9), a 16:10 screen, a MacBook
WINDOWS = [(1920, 1080), (1440, 900), (1512, 982)]

# A real one-pixel PNG, so the faces and gifts are drawn as images
A_PICTURE = "data:image/png;base64," + base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
    "0000000c4944415408d763f8cfc000000301010018dd8db40000000049454e44ae426082"
)).decode()

LONG_FACT = "Sämst på att höra av sig till gamla kompisar (men tänker på dem varje dag, lovar)"
FAMILY = {
    "personas": [
        {"id": f"p{n}", "name": name, "good_at": ["Att laga mat"], "bad_at": ["Att föra kalender"],
         "facts": [LONG_FACT, "Svetsar hellre en möbel än köper en på IKEA (möblerna väger mer än bilen)", "Pluggar"]}
        for n, name in enumerate(["Sakarias", "Hedvig", "Stella", "Didrik", "Linus", "Niko"])
    ],
}


@pytest.fixture
def table(tmp_path):
    (tmp_path / "personas.json").write_text(json.dumps(FAMILY), encoding="utf-8")
    table = Table(tmp_path)
    table.live.banks = personas.add_to_banks(table.live.banks, personas.load(tmp_path / "personas.json"))
    yield table
    table.close()


def everyone_joins(table):
    tokens = {}
    for persona in FAMILY["personas"]:
        status, answer = table.request("POST", "/api/join", {"name": persona["name"], "selfie": A_PICTURE, "persona": persona["id"]})
        assert status == 200, answer
        tokens[table.live.player_for(answer["token"])] = answer["token"]
    return tokens


class Chrome:
    """Headless Chrome, spoken to over the DevTools protocol on a pipe: messages are JSON, each ended by a NUL."""

    def __init__(self, profile):
        self.to_chrome_read, self.to_chrome = os.pipe()
        self.from_chrome, self.from_chrome_write = os.pipe()
        self.process = subprocess.Popen(
            [CHROME, "--headless=new", "--remote-debugging-pipe", "--no-first-run", "--hide-scrollbars", "--mute-audio",
             f"--user-data-dir={profile}", "about:blank"],
            pass_fds=(3, 4), preexec_fn=self._chrome_reads_3_and_writes_4,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        os.close(self.to_chrome_read)
        os.close(self.from_chrome_write)
        self.unread = b""
        self.next_id = 0

    def _chrome_reads_3_and_writes_4(self):
        os.dup2(self.to_chrome_read, 3)
        os.dup2(self.from_chrome_write, 4)

    def send(self, method, session=None, **params):
        self.next_id += 1
        message = {"id": self.next_id, "method": method, "params": params}
        if session:
            message["sessionId"] = session
        os.write(self.to_chrome, json.dumps(message).encode() + b"\0")
        while True:
            answer = self._receive()
            if answer.get("id") == self.next_id:
                assert "error" not in answer, answer
                return answer["result"]

    def _receive(self):
        while b"\0" not in self.unread:
            chunk = os.read(self.from_chrome, 65536)
            assert chunk, "Chrome hung up"
            self.unread += chunk
        message, self.unread = self.unread.split(b"\0", 1)
        return json.loads(message)

    def close(self):
        self.process.kill()
        self.process.wait()
        os.close(self.to_chrome)
        os.close(self.from_chrome)


def what_does_not_fit(table, width, height):
    with tempfile.TemporaryDirectory() as profile:
        chrome = Chrome(profile)
        try:
            target = chrome.send("Target.createTarget", url="about:blank")["targetId"]
            tab = chrome.send("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
            chrome.send("Emulation.setDeviceMetricsOverride", tab, width=width, height=height, deviceScaleFactor=1, mobile=False)
            chrome.send("Page.navigate", tab, url=f"{table.base}/screen?fitcheck")
            give_up_at = time.monotonic() + 30
            while time.monotonic() < give_up_at:
                report = chrome.send("Runtime.evaluate", tab, expression="document.getElementById('fitcheck')?.textContent || ''")
                if report["result"]["value"]:
                    return json.loads(report["result"]["value"])["problems"]
                time.sleep(.3)
            raise AssertionError(f"the fit check did not report at {width}×{height}")
        finally:
            chrome.close()


def assert_the_screen_fits(table, phase):
    with ThreadPoolExecutor(len(WINDOWS)) as browsers:
        found = list(browsers.map(lambda size: (size, what_does_not_fit(table, *size)), WINDOWS))
    problems = [f"{phase} at {w}×{h}: {problem}" for (w, h), listed in found for problem in listed]
    assert not problems, "\n".join(problems)


def test_the_big_screen_fits_its_window_in_every_phase(table):
    tokens = everyone_joins(table)
    ids = list(tokens)
    assert_the_screen_fits(table, "the lobby")

    table.must(tokens[ids[0]], "start")
    for player in ids[:4]:
        table.must(tokens[player], "unwrap", photo=A_PICTURE)
    assert_the_screen_fits(table, "unwrapping")

    stealer, defender = ids[1], ids[0]
    table.must(tokens[stealer], "steal", gift=1)
    table.pass_time(10)
    assert_the_screen_fits(table, "picking the duel")

    table.must(tokens[defender], "pick_duel", category="trivia")
    assert_the_screen_fits(table, "a trivia question")

    answer_the_round(table, tokens, right_for=stealer, wrong_for=defender)
    assert_the_screen_fits(table, "a round's answer")

    while table.state["steal"]["duel"]["status"] == duel.RUNNING:
        table.must(tokens[stealer], "next_round")
        answer_the_round(table, tokens, right_for=stealer, wrong_for=defender)
    table.pass_time(6)

    table.must(tokens[ids[2]], "steal", gift=1)
    table.host("declare_winner", player=ids[2])
    table.pass_time(6)
    table.pass_time(6)
    assert table.state["quick"]["is_open"]
    table.must(tokens[ids[0]], "quick_answer", value=table.state["quick"]["answer"])
    assert_the_screen_fits(table, "a quick question")
    for player in ids[1:]:
        table.must(tokens[player], "quick_answer", value=table.state["quick"]["options"][0])
    assert_the_screen_fits(table, "a quick question's answer")

    for player in ids[4:]:
        table.must(tokens[player], "unwrap", photo=A_PICTURE)
    for player in ids:
        if table.state["players"][player]["steal_attempts_left"]:
            table.must(tokens[player], "done_stealing")
    assert table.state["phase"] == "ended"
    assert_the_screen_fits(table, "the end")


def answer_the_round(table, tokens, right_for, wrong_for):
    right = table.state["steal"]["duel"]["round"]["answer"]
    table.must(tokens[right_for], "answer", value=right)
    table.must(tokens[wrong_for], "answer", value=right + " fel")


def test_the_fit_check_reports_a_window_the_duel_does_not_fit(table):
    tokens = everyone_joins(table)
    ids = list(tokens)
    table.must(tokens[ids[0]], "start")
    table.must(tokens[ids[0]], "unwrap", photo=A_PICTURE)
    table.must(tokens[ids[1]], "steal", gift=1)
    table.pass_time(10)
    portrait = (700, 1000)
    assert what_does_not_fit(table, *portrait)
