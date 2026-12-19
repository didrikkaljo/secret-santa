# Secret Santa steal game (hemmafest-versionen)

Ett partyspel för julklappsbyte där paket kan stjälas. Alla spelar på mobilen och storskärmen visar paketen. När
någon försöker stjäla spelas en animation. Den här versionen är en fork av Joel Källins spel, ombyggd för 5–6 personer
hemma i soffan: ingen behöver sitta som värd, för mobilerna sköter duellerna själva. Allt är på svenska.

Spelet körs på en laptop på samma wifi som mobilerna. Det behöver Python 3.11 eller senare och inga paket.

## Start a game

```sh
python3 server.py
```

The terminal prints four lines:

```
Phones:      http://192.168.1.20:8080/play
Big screen:  http://192.168.1.20:8080/screen
Host:        http://192.168.1.20:8080/host#<key>
Host key:    <key>
```

1. Öppna **Big screen** på TV:n. Klicka en gång för att slå på ljudet och tryck F för helskärm.
2. Alla skannar QR-koden, skriver sitt namn och tar en selfie.
3. När alla är med trycker någon på **Starta spelet** på sin mobil.

**Host**-sidan behövs inte för att spela. Den är en nödutgång om något krånglar, till exempel en mobil som dör mitt i
en duell, och nyckeln är bara din.

For a clean game, `./fresh-start.sh` moves the previous game to a `backup-<date>-data/` folder and starts an empty
one. Nothing is deleted.

Settings, all optional, as environment variables:

| Variable | What it does | Default |
|---|---|---|
| `SANTA_PORT` | The port to serve on | `8080` |
| `SANTA_HOST_KEY` | The admin key | random each start |
| `SANTA_PUBLIC_URL` | The address phones use, if the guessed Wi-Fi address is wrong | `http://<wifi address>:<port>` |
| `SANTA_DATA` | Where the game and the photos are saved | `data/` |

## Så går spelet till

1. **Turer.** Turordningen lottas vid start. När det är din tur öppnar du ett paket inför alla och fotar det med
   mobilen. Fotot är paketet från och med då.
2. **Stölder.** Alla har **2 stöldförsök** under hela spelet, och de kan användas när som helst på vilket paket som
   helst. Ett försök är förbrukat när stölden startar, vinst eller förlust. En stöld i taget, och turerna väntar.
3. **Låsta paket.** Ett paket som har stulits 2 gånger är låst och kan inte stjälas igen.
4. **Dueller.** Försvararen väljer duell på sin mobil när animationen är slut:
   - **Trivia:** flerval på mobilen. Snabbast rätt svar tar ronden.
   - **Matte:** skriv svaret. Snabbast rätt svar tar ronden.
   - **Gissa siffran:** skriv en gissning. Storskärmen räknar upp till svaret och närmast tar ronden.
   - **Reaktionstest:** tryck när mobilen blir grön. Snabbast tar ronden, och tjuvstart förlorar. Tiden mäts på
     mobilen, så eftersläpning på wifi spelar ingen roll.
   - **Sten, sax, påse:** välj i hemlighet. Oavgjort spelas om.
   - **50/50:** ett påstående om er två, till exempel att den som fyller år tidigast vinner. **De andra röstar** på
     mobilen om vem som stämmer.
   - **Scen:** båda gör samma uppgift (dans, jultal, TV-shop…) och **de andra röstar** på bästa insatsen.

   Alla dueller utom scen är bäst av 3 (sten, sax, påse: först till 2). Oavgjort går alltid till försvararen. Vem
   som helst kan trycka på **Nästa rond** och på **Räkna rösterna nu**, om någon har lagt undan mobilen.
5. **En vunnen stöld** byter paketen. Om den som stal inte hade något paket än tar försvararen dennes plats i kön.
6. **Slutet.** När sista paketet är öppnat blir det automatiskt sista chansen. Den som inte vill stjäla mer trycker
   **Jag är klar**. När ingen har några stölder kvar slutar spelet, och storskärmen visar vem som går hem med vad.

## When something goes wrong

- **A phone was closed or locked:** open the page again. The phone remembers who it is.
- **A new phone, or a private tab:** on the admin page, tap the player and show their rejoin QR code.
- **A mistake:** every change is saved as its own file in `data/states/`. The admin page lists them, and
  **Back to here** returns the game to any earlier point.
- **The laptop restarts:** start the server again. The game goes on from the last change.

The admin page can also rename players, add a player without a phone, move or delete gifts, give or take a steal
attempt, cancel a duel, judge a round or declare a duel's winner by hand.

## Change the questions

The questions are plain JSON files in `game/banks/`. Only the admin page can see them.

| File | What it holds |
|---|---|
| `trivia.json` | `{"id", "question", "answer", "wrong"}`, with exactly three wrong options for the multiple choice |
| `guesstimates.json` | `{"id", "question", "unit", "answer"}`, the answer a number |
| `fifty_fifty.json` | `{"id", "wins", "opposite"}`, a trait and its opposite; one of the two is drawn |
| `tasks.json` | the stage tasks and the animals |

Every id must be unique within its file. A question is not asked again until its whole file has been used.

The banks are in Swedish. The answers were checked for the 22 December party, but read through the ones you use.

## Tests

```sh
uv run pytest
```

## Notes

- The fonts come from Google Fonts. Without internet the pages fall back to system fonts and still work.
- Photos and selfies stay on the laptop, in `data/photos/`. They are not in this repository and never leave the
  local network.

## Licence

MIT. See `LICENSE`.
