"""HTTP in front of the live game. Thin: read the request, call the game, answer.

Run with:  python3 server.py
Players and the big screen get the public view only; host routes need the key
printed at start.
"""

from __future__ import annotations

import json
import os
import queue
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from game import live as live_game
from game import figures, personas, qr, store, tasks
from game.errors import RuleError

ROOT = Path(__file__).parent
STATIC_FOLDER = ROOT / "static"
PAGES = {
    "/play": "play.html",
    "/screen": "screen.html",
    "/host": "host.html",
    "/sidospel": "side-play.html",
    "/sidoskarm": "side-screen.html",
}
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".mp3": "audio/mpeg",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
}
MAX_BODY_BYTES = 9 * 1024 * 1024  # a photo as base64 inside JSON
SLOW_REQUEST_SECONDS = 1.0  # a move that takes longer is printed, with where the time went
PING_SECONDS = 5  # how fast a dropped phone is noticed; a page that hears no ping reconnects
HTTPS_IDLE_SECONDS = 60  # a kept-alive https connection nobody uses is closed, so its thread ends


class NotAllowed(Exception):
    """The request carries no valid token or host key."""


class Handler(BaseHTTPRequestHandler):
    live: live_game.LiveGame
    host_key: str
    secure = False  # True on the https listener, which only sidospelet's tilt controller uses
    tilt_url: str | None = None  # where "Luta" leads; None when there is no https listener

    # --- GET ----------------------------------------------------------------

    def do_GET(self) -> None:
        url = urlparse(self.path)
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        try:
            if url.path == "/":
                self._redirect("/play")
            elif url.path in PAGES:
                self._send_file(STATIC_FOLDER / PAGES[url.path])
            elif url.path.startswith("/static/"):
                self._send_static(url.path.removeprefix("/static/"))
            elif url.path.startswith("/photos/"):
                self._send_photo(url.path.removeprefix("/photos/"))
            elif url.path == "/events":
                self._stream(self._subscriber_for(query))
            elif url.path == "/qr":
                self._send_qr(query.get("text", ""))
            elif url.path == "/api/info":
                self._send_json({"play_url": self.live.play_url, "personas": self.live.join_options()})
            elif url.path == "/api/me":
                self._send_json({"player": self._player(query.get("token"))})
            elif url.path == "/api/host/history":
                self._require_host(query.get("host_key"))
                self._send_json(self.live.all_changes())
            elif url.path == "/api/host/banks":
                self._require_host(query.get("host_key"))
                self._send_json(self.live.banks)
            else:
                self._send_json({"error": "Not found."}, status=404)
        except NotAllowed:
            self._send_json({"error": "Not allowed."}, status=401)

    # --- POST ---------------------------------------------------------------

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        started = time.monotonic()
        try:
            body = self._read_json()
            body_arrived = time.monotonic()
            if path == "/api/client-error":
                self._print_page_error(body)
                answer = {}
            elif path == "/api/join":
                answer = {"token": self.live.join(body.get("name", ""), body.get("selfie"), body.get("persona"), body.get("figure"))}
            elif path == "/api/rejoin":
                answer = {"token": self.live.rejoin(str(body.get("code", "")))}
            elif path == "/api/settings":
                self.live.change_settings(body)  # from the big screen, which has no token; only in the lobby
                print(f"{time.strftime('%H:%M:%S')} settings from {self.client_address[0]}: {body}", flush=True)
                answer = {}
            elif path == "/api/side/result":
                self.live.side.result(body.get("key"), body.get("order"))  # from the big screen, which has no token
                answer = {}
            elif path.startswith("/api/host/"):
                self._require_host(self.headers.get("X-Host-Key"))
                answer = self.live.host(path.removeprefix("/api/host/"), body)
            else:
                answer = self._player_move(path, self._player(self.headers.get("X-Token")), body)
            self._send_json(answer)
            self._report_if_slow(path, started, body_arrived)
        except NotAllowed:
            self._refuse(path, 401, "Not allowed.")
        except RuleError as refusal:
            self._refuse(path, 400, str(refusal))
        except (KeyError, TypeError, ValueError) as malformed:
            self._refuse(path, 400, f"Malformed request: {malformed}")

    def _report_if_slow(self, path: str, started: float, body_arrived: float) -> None:
        finished = time.monotonic()
        took_long = finished - started > SLOW_REQUEST_SECONDS
        if took_long:
            size = int(self.headers.get("Content-Length") or 0) // 1024
            print(
                f"{time.strftime('%H:%M:%S')} slow {self.client_address[0]} {path}: {size} KB arrived in "
                f"{body_arrived - started:.1f}s, handled in {finished - body_arrived:.1f}s",
                flush=True,
            )

    def _print_page_error(self, body: dict[str, Any]) -> None:
        """A page reports its own failures here, so the host can see what a phone could not show."""
        what = str(body.get("what", ""))[:600]
        print(f"{time.strftime('%H:%M:%S')} page error {self.client_address[0]}: {what}", flush=True)

    def _refuse(self, path: str, status: int, why: str) -> None:
        """Every refused move is printed, so the host can see why a phone could not do something."""
        print(f"{time.strftime('%H:%M:%S')} refused {self.client_address[0]} {path}: {why}", flush=True)
        self._send_json({"error": why}, status=status)

    def _player_move(self, path: str, player_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if path == "/api/unwrap":
            self.live.unwrap(player_id, body.get("photo"))
        elif path == "/api/steal":
            self.live.steal(player_id, int(body["gift"]))
        elif path == "/api/start":
            self.live.start(player_id)
        elif path == "/api/done_stealing":
            self.live.stop_stealing(player_id)
        elif path == "/api/pick_duel":
            self.live.pick_duel(player_id, str(body["category"]))
        elif path == "/api/answer":
            self.live.answer(player_id, body.get("value"), passing=bool(body.get("pass")))
        elif path == "/api/vote":
            self.live.vote(player_id, str(body["for"]))
        elif path == "/api/count_votes":
            self.live.count_votes(player_id)
        elif path == "/api/power":
            self.live.use_power(player_id, str(body["kind"]), body)
        elif path == "/api/next_round":
            self.live.next_round(player_id)
        elif path == "/api/quick_answer":
            self.live.quick_answer(player_id, body.get("value"))
        elif path == "/api/bet":
            self.live.place_bet(player_id, str(body["for"]))
        elif path == "/api/react":
            self.live.react(player_id, body.get("emoji"))
        elif path.startswith("/api/side/"):
            return self._side_move(path.removeprefix("/api/side/"), player_id, body)
        else:
            raise RuleError("Okänt drag.")
        return {}

    def _side_move(self, move: str, player_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """Sidospelet. Kept out of the game: these moves never touch its state or its record."""
        room = self.live.side
        if move == "input":
            room.steer(player_id, body.get("turn"), body.get("seq"), body.get("aim"))
            return {}
        if move == "join":
            room.join(player_id)
            return {"side": room.view_for_phone(), "tilt_url": self.tilt_url}
        if move == "leave":
            room.leave(player_id)
        elif move == "hold":
            room.hold(player_id, bool(body.get("down")), body.get("rtt"), secure=self.secure)
        elif move == "go":
            room.go(player_id)
        else:
            raise RuleError("Okänt drag.")
        return {"side": room.view_for_phone()}

    # --- who is asking ------------------------------------------------------

    def _player(self, token: str | None) -> str:
        player_id = self.live.player_for(token)
        if player_id is None:
            raise NotAllowed
        return player_id

    def _require_host(self, key: str | None) -> None:
        key_matches = key is not None and secrets.compare_digest(key, self.host_key)
        if not key_matches:
            raise NotAllowed

    def _subscriber_for(self, query: dict[str, str]) -> live_game.Subscriber:
        """A stream is the host's with the host key, a player's with a token, the big screen's with neither."""
        if "host_key" in query:
            self._require_host(query["host_key"])
            return self.live.subscribe(live_game.HOST)
        if "token" in query:
            return self.live.subscribe(live_game.PLAYER, self._player(query["token"]))
        return self.live.subscribe(live_game.PUBLIC)

    # --- answering ----------------------------------------------------------

    def _stream(self, subscriber: live_game.Subscriber) -> None:
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            if self.secure:
                # The https listener keeps connections open, and a stream has no length: it ends the connection.
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            # Small events back to back: without this, Nagle can hold one back for up to 40 ms mid-turn.
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            while True:
                try:
                    event, data = subscriber.events.get(timeout=PING_SECONDS)
                except queue.Empty:
                    event, data = "ping", json.dumps({"version": self.live.version()})
                self.wfile.write(f"event: {event}\ndata: {data}\n\n".encode())
                self.wfile.flush()
                if event == live_game.GONE_EVENT:
                    break
        except OSError:
            pass  # the phone went away; it will open a new stream when it is back
        finally:
            self.live.unsubscribe(subscriber)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY_BYTES:
            raise RuleError("That is too large to send.")
        body = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(body, dict):
            raise ValueError("expected a JSON object")
        return body

    def _send_json(self, body: Any, status: int = 200) -> None:
        self._send_bytes(json.dumps(body).encode(), "application/json", status)

    def _send_bytes(self, data: bytes, content_type: str, status: int = 200, cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, to: str) -> None:
        self.send_response(302)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send_static(self, relative: str) -> None:
        path = (STATIC_FOLDER / relative).resolve()
        is_inside_static_folder = STATIC_FOLDER.resolve() in path.parents
        if is_inside_static_folder:
            self._send_file(path)
        else:
            self._send_json({"error": "Not found."}, status=404)

    def _send_file(self, path: Path) -> None:
        is_a_known_kind_of_file = path.is_file() and path.suffix in CONTENT_TYPES
        if not is_a_known_kind_of_file:
            self._send_json({"error": "Not found."}, status=404)
            return
        self._send_bytes(path.read_bytes(), CONTENT_TYPES[path.suffix])

    def _send_photo(self, name: str) -> None:
        figure = figures.file_for(name)
        if figure is not None:
            self._send_bytes(figure.read_bytes(), "image/svg+xml", cache="max-age=3600")
            return
        photo = store.saved_photo(self.live.photos_folder, name)
        if photo is None:
            self._send_json({"error": "Not found."}, status=404)
            return
        path, content_type = photo
        self._send_bytes(path.read_bytes(), content_type, cache="max-age=86400, immutable")

    def _send_qr(self, text: str) -> None:
        try:
            self._send_bytes(qr.svg(text).encode(), "image/svg+xml")
        except ValueError as too_long:
            self._send_json({"error": str(too_long)}, status=400)

    def log_message(self, format: str, *args: Any) -> None:
        pass  # twenty phones holding streams would drown the terminal


class GameServer(ThreadingHTTPServer):
    # The default queue of 5 waiting connections overflows when a room of phones connects at once,
    # and a dropped connection shows on the phone as an upload that hangs.
    request_queue_size = 128

    def handle_error(self, request: Any, client_address: Any) -> None:
        phone_hung_up = isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError))
        if phone_hung_up:
            return  # a locked phone or a closed tab; it reconnects by itself
        super().handle_error(request, client_address)


class SecureHandler(Handler):
    """The same routes over https, for the tilt controller. HTTP/1.1, so a turn does not pay for a new handshake."""

    protocol_version = "HTTP/1.1"
    secure = True
    timeout = HTTPS_IDLE_SECONDS


class SecureGameServer(GameServer):
    def handle_error(self, request: Any, client_address: Any) -> None:
        if isinstance(sys.exc_info()[1], ssl.SSLError):
            return  # a phone that has not accepted the certificate yet drops the connection; that is expected
        super().handle_error(request, client_address)


def make_server(
    live: live_game.LiveGame, host_key: str, address: str = "0.0.0.0", port: int = 8080, tilt_url: str | None = None
) -> ThreadingHTTPServer:
    bound_handler = type("BoundHandler", (Handler,), {"live": live, "host_key": host_key, "tilt_url": tilt_url})
    server = GameServer((address, port), bound_handler)
    server.daemon_threads = True
    return server


def make_https_server(
    live: live_game.LiveGame, host_key: str, certificate: tuple[Path, Path], address: str = "0.0.0.0", port: int = 8443,
    tilt_url: str | None = None,
) -> ThreadingHTTPServer:
    """A second listener on the same game, over TLS. Only sidospelet's tilt controller is sent here."""
    bound_handler = type("BoundSecureHandler", (SecureHandler,), {"live": live, "host_key": host_key, "tilt_url": tilt_url})
    server = SecureGameServer((address, port), bound_handler)
    server.daemon_threads = True
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(*certificate)
    # The handshake happens in the connection's own thread, so a phone stuck at the warning blocks nobody else.
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    return server


def certificate_for(folder: Path, hostname: str) -> tuple[Path, Path] | None:
    """A self-signed certificate for this address, made with openssl the first time. None if it cannot be made.

    Named after the address, so moving to another network makes a new one rather than one Safari rejects outright.
    """
    certificate, key = folder / f"cert-{hostname}.pem", folder / f"key-{hostname}.pem"
    if certificate.exists() and key.exists():
        return certificate, key
    if shutil.which("openssl") is None:
        return None
    is_an_address = hostname.replace(".", "").isdigit()
    names = f"{'IP' if is_an_address else 'DNS'}:{hostname},IP:127.0.0.1,DNS:localhost"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "60",
                "-keyout", str(key), "-out", str(certificate), "-subj", "/CN=sidospelet",
                "-addext", f"subjectAltName={names}",
            ],
            check=True, capture_output=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return certificate, key


def open_https(
    live: live_game.LiveGame, host_key: str, folder: Path, hostname: str, port: int, enabled: bool = True
) -> tuple[ThreadingHTTPServer, str] | None:
    """The https listener and the address "Luta" leads to, or None: then everyone steers with their thumbs."""
    if not enabled:
        return None
    certificate = certificate_for(folder, hostname)
    if certificate is None:
        print("Https:       off (no certificate: is openssl installed?). Sidospelet is played with thumbs.")
        return None
    tilt_url = f"https://{hostname}:{port}/sidospel"
    try:
        server = make_https_server(live, host_key, certificate, port=port, tilt_url=tilt_url)
    except (OSError, ssl.SSLError) as failure:
        print(f"Https:       off ({failure}). Sidospelet is played with thumbs.")
        return None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, tilt_url


def _address_on_the_wifi() -> str:
    """The laptop's address as phones see it. Opens no connection: a UDP socket only picks a route."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.168.0.1", 9))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def main() -> None:
    port = int(os.environ.get("SANTA_PORT", "8080"))
    host_key = os.environ.get("SANTA_HOST_KEY") or secrets.token_urlsafe(6)
    base = os.environ.get("SANTA_PUBLIC_URL") or f"http://{_address_on_the_wifi()}:{port}"
    data_folder = Path(os.environ.get("SANTA_DATA") or ROOT / "data")
    personas_file = Path(os.environ.get("SANTA_PERSONAS") or ROOT / "personas.json")
    set_up = personas.load(personas_file)
    banks = personas.add_to_banks(tasks.load_banks(), set_up)
    asked_file = Path(os.environ.get("SANTA_ASKED") or ROOT / "asked-questions.json")
    live = live_game.LiveGame(
        banks, data_folder / "photos", data_folder=data_folder, play_url=f"{base}/play", asked_file=asked_file,
        quick_questions=os.environ.get("SANTA_QUICK", "1") != "0",
    )
    live.run_clock()
    https = open_https(
        live, host_key, data_folder / "https", urlparse(base).hostname or "127.0.0.1",
        port=int(os.environ.get("SANTA_HTTPS_PORT", "8443")), enabled=os.environ.get("SANTA_HTTPS", "1") != "0",
    )
    tilt_url = https[1] if https else None
    server = make_server(live, host_key, port=port, tilt_url=tilt_url)
    print(f"Phones:      {base}/play")
    print(f"Big screen:  http://localhost:{port}/screen  (on this computer, so it stays awake; elsewhere {base}/screen)")
    print(f"Host:        {base}/host#{host_key}")
    print(f"Host key:    {host_key}")
    if tilt_url:
        print(f"Tilt:        {tilt_url}  (sidospelet only; phones accept the certificate once)")
    if set_up["personas"]:
        print(f"Personas:    {', '.join(p['name'] for p in set_up['personas'])} ({len(set_up['about_us'])} family questions)")
    else:
        print(f"Personas:    none ({personas_file.name} not found): players pick their own names")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
