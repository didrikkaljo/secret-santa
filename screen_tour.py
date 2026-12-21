"""The screen tour: plays the bots' evening (tests/evening.py) up to a named moment, stops there and keeps serving it.

The game then stands still: the clock is the tour's, so nothing moves on until the tour is stopped. Open the big
screen and the phones at the addresses it prints, and take the pictures.

    python3 screen_tour.py --list
    python3 screen_tour.py duell-rps
    python3 screen_tour.py kraft-shield --port 8097 --seed 3

A phone is a seat: /play?seat=N in its own tab. The seat finds its player in the browser's storage, so run the
printed line in that tab once (on the same address), then reload it.

Uses its own empty data folder, so a running game is never touched. Stop it with Ctrl-C.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

from game import powers, rules
from tests.evening import STOPS, Evening, Stopped


def roles_at_this_moment(evening: Evening) -> dict[str, list[str]]:
    """What each player is doing now, so the right phone can be picked for a picture."""
    state = evening.state
    steal = state["steal"]
    roles: dict[str, list[str]] = {player: [] for player in state["players"]}
    if rules.who_is_up(state):
        roles[rules.who_is_up(state)].append("står på tur")
    if steal:
        roles[steal["stealer"]].append("stjäl")
        roles[steal["owner"]].append("försvarar")
        picker = steal.get("picker", steal["owner"])
        if steal["duel"]["status"] == "choosing":
            roles[picker].append("väljer duell")
    for player in state["players"].values():
        power = player["power"]
        if power:
            roles[player["id"]].append(f"{powers.POWERS[power['kind']]['title']}{' (använd)' if power['used'] else ''}")
        roles[player["id"]].append(f"{player['steal_attempts_left']} stölder kvar")
    return roles


def main() -> int:
    parser = argparse.ArgumentParser(description="Stops the bots' evening at a named moment, for pictures of the pages.")
    parser.add_argument("moment", nargs="?", help="where to stop; --list shows them")
    parser.add_argument("--list", action="store_true", help="list the moments")
    parser.add_argument("--port", type=int, default=8097)
    parser.add_argument("--seed", type=int, default=1, help="another seed is another evening")
    arguments = parser.parse_args()
    if arguments.list or not arguments.moment:
        print("\n".join(STOPS))
        return 0
    if arguments.moment not in STOPS:
        print(f"Inget stopp heter {arguments.moment}. Välj ett av:\n" + "\n".join(STOPS), file=sys.stderr)
        return 2

    data_folder = Path(tempfile.mkdtemp(prefix="screen-tour-")) / "data"
    evening = Evening(data_folder, arguments.seed, port=arguments.port, stop_at=arguments.moment, clock_starts_at=time.time())
    try:
        evening.play()
    except Stopped:
        pass
    else:
        print(f"Kvällen tog slut utan att nå {arguments.moment}. Prova ett annat --seed.", file=sys.stderr)
        evening.close()
        return 1

    print(f"Stannat vid: {arguments.moment} (seed {arguments.seed}, {evening.moves} drag)")
    print(f"Tv:n:        {evening.base}/screen")
    roles = roles_at_this_moment(evening)
    in_seat_order = sorted(evening.state["players"].values(), key=lambda player: player["number"])
    for seat, player in enumerate(in_seat_order, start=1):
        token = evening.tokens[player["id"]]
        print(f"Plats {seat}:     {evening.base}/play?seat={seat}  {player['name']}: {', '.join(roles[player['id']])}")
        print(f"             localStorage.setItem('secret-santa-token-seat-{seat}', '{token}')")
    print("Ctrl-C stoppar.", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        evening.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
