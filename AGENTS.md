# Working on this repository

A phone-and-big-screen Christmas game. `README.md` has the game rules as players and the host see them; read it first.

## Layout

| Path | Job |
|---|---|
| `server.py` | HTTP server (standard library `ThreadingHTTPServer`): pages, photos, the event stream, the moves |
| `game/rules.py` | The core rules: join, start, unwrap, start a steal, resolve it, last call, end |
| `game/duel.py` | What every duel shares: the category, the start, the winner on a draw |
| `game/rounds.py` | The best-of-three duels: answers from the phones, votes from the room, the guesstimate count-up |
| `game/phone_duel.py` | The duel moves a phone may make: the pick (with the handicap), answers, votes, next round |
| `game/powers.py` | The superpowers: dealt one each at the start, used once, announced when used |
| `game/personas.py` | Loads `personas.json`: who plays, their handicaps, and the family questions |
| `game/awards.py` | Stilpoäng and the end screen's awards, counted from `state["log"]`, the record of every settled steal |
| `game/quick.py` | Snabbfrågor: after every second duel the clock asks everyone one question, for stilpoäng |
| `game/bets.py` | Satsningar: the others bet on a duel's winner until its first round is over; not on duels the room judges |
| `game/reactions.py` | Which emojis a phone may throw at the big screen, and how often. Not part of the state |
| `game/asked.py` | What earlier games asked, kept in `asked-questions.json`, so a new game does not repeat it |
| `game/questions.py` | Draws a question from a bank, without repeats until the bank is used up |
| `game/tasks.py` | Loads the banks and draws stage tasks |
| `game/host_actions.py` | The host's fixes: rename, move a gift, give back a steal, declare a winner |
| `game/public_view.py` | What the big screen and the phones may see. The one place secrecy is enforced |
| `game/live.py` | The one live game: state, lock, clock, listeners, and the record of every change |
| `game/store.py`, `game/identity.py`, `game/qr.py` | Saving to disk, phone tokens and rejoin codes, a QR encoder |
| `game/banks/*.json` | The questions and tasks. Never sent to players |
| `static/screen.html` | Big screen |
| `static/host.html` | Admin page |
| `static/play.html` | Phone page |
| `static/theme.css` | The house look every page shares: colours, typefaces, and parts like the gift tag and the round dots. Kvällens bild reads its colours too |
| `static/julbladet.css` | The new house look, Julbladet: the game as a Christmas newspaper printed as a comic. The pages move to it one by one, and `theme.css` goes when the last one has |
| `static/julbladet.html` | The pattern sheet for Julbladet: every part and the scenes it was drawn for. `/static/julbladet.html?visa=bord` (or `duell`, `mobil`, `skylt`), `&kvall` for the evening edition |
| `static/wreaths.js`, `.css` | The two wreaths at the top of the big screen |
| `static/challenger.js`, `.css` | The nine takeover animations and all sound, synthesized in the browser |
| `static/stickers.js` | The photo editor on the phone: colour filters and Christmas stickers, all done on the phone |
| `static/narrator.js` | The big screen's Swedish voice: says what happened, then a dry remark. R turns it off |
| `static/family-lines.js` | The narrator's remarks about the people playing. Private like `personas.json`, never committed; `family-lines.example.js` shows the shape |
| `static/memento.js` | Kvällens bild: the end of the evening drawn on a canvas, saved from the big screen or a phone |
| `static/figures/*.svg`, `game/figures.py` | The animated Christmas figures a player can join as instead of a selfie |
| `game/gift_names.py` | The gifts' nicknames, shuffled at the start of a game |
| `static/fitcheck.js` | Loaded by `/screen?fitcheck`: lists what does not fit the window, for `tests/test_screen_fits.py` |

## How it fits together

- **Pure rules.** Every move in `game/` takes a state and returns a new state (a deep copy), or raises `RuleError`
  with a sentence the host can read. No I/O, no clock and no global randomness in the rules: time and `random.Random`
  are passed in. The state is plain JSON.
- **One live game.** `LiveGame` applies a move under one lock, writes the new state as the next file in
  `data/states/`, and sends every listener its view. Rewinding is a new change, so nothing is ever lost.
- **Server-sent events.** `/events` sends the full view on every change and a ping every 5 seconds with the version
  number. The big screen also gets `reaction` events, the emojis thrown from the phones: they change nothing, are
  never recorded, and so carry no version. Pages reconnect after 12 seconds of silence and fetch again when they are
  behind. A page never needs history: the latest view is everything.
- **The phones run the game.** Nobody has to sit out as host: any player starts the game, the defender picks the
  duel, the duelists answer on their phones and the others vote. The rules judge every answer on the server, so a
  phone sends what was answered, never who won. Lag must not decide a round: quiz answers are ordered by when the
  server received them, and the reaction test is timed on the phone itself. Anyone can move a duel on or count the
  votes so far, so a locked phone cannot hold up the game. The host page stays as the way to fix a stuck game.
- **Secrecy.** The banks never leave the server except to the host. A round's answer, what each duelist answered,
  and who voted for whom stay hidden until the round is closed. Whom a player bet on stays hidden until betting
  closes. Which superpower a player holds is theirs alone until they use it, and a Fusklapp's struck-out options
  reach only its user. Any new field that reaches players goes through `game/public_view.py`.
- **Personas are private.** `personas.json` is about real people and is never committed; the fork is public.
  `personas.example.json` shows the shape. The family questions' answers are in the banks, so they never reach a phone.
- **The clock.** Three things move on their own: a finished steal is resolved after its result has been on the
  screens for a few seconds (and after a guesstimate count-up has finished), a round answered on the phones closes
  when its time is up, and between steals a snabbfråga opens and closes (`SANTA_QUICK=0` turns them off).
  Last call and the end follow from moves: the last unwrap opens last call, and the game ends when nobody has a
  steal attempt left.
- **Language.** Everything people read is in Swedish: the pages, the banks and the rule messages. The code and its
  comments stay in English.

## Commands

```sh
python3 server.py        # run a game; prints the phone, big screen and admin addresses
./fresh-start.sh         # back up data/ and start an empty game
uv run pytest            # the tests (test_screen_fits.py needs Chrome, else it is skipped)
uvx ruff check --select F game tests server.py
```

To try a change without touching a running game, start a second server with its own port and folder:
`SANTA_PORT=8097 SANTA_HOST_KEY=trial SANTA_DATA=/tmp/santa-trial python3 server.py`.

## Conventions

- Python 3.11+, standard library only. No packages at runtime; `pytest` is the only dev dependency.
- The pages are single HTML files with inline CSS and JavaScript, no build step and no framework.
- Name every condition. A compound boolean or a branch gets a named variable or a small predicate, so the code reads
  as the rule: `takeover_has_ended(steal, now)`, `stealer_is_strictly_closer`, `isAPlainNumber`.
- A public function tells the story in named steps; intermediate values get names that say what they are.
- Few comments. A comment says why, or flags a trap; never what the next line does.
- Messages to people are plain Swedish sentences: "En annan stöld pågår. En i taget."
- Tests are named as rules (`test_equally_close_guesses_give_the_round_to_the_defender`) and test behaviour
  through the public moves. `tests/test_server.py` plays whole games over real HTTP with a clock the test controls.
- Never commit `data/` or `backup-*-data/`: they hold the players' selfies and gift photos.
