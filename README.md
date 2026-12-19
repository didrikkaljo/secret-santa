# Secret Santa steal game (förjulsversionen)

Ett julklappsspel där paket kan stjälas. Alla spelar på mobilen och storskärmen visar paketen. När någon försöker
stjäla spelas en animation. Den här versionen är en fork av Joel Källins spel, ombyggd för syskonens förjul med
5–6 personer i soffan: ingen behöver sitta som värd, för mobilerna sköter duellerna själva. Alla har en hemlig
superkraft, duellerna kan handla om familjen, och man kan klistra tomteluva på sin selfie. Allt är på svenska.

Spelet körs på en laptop på samma wifi som mobilerna. Det behöver Python 3.11 eller senare och inga paket.

## Start a game

```sh
python3 server.py
```

The terminal prints four lines:

```
Phones:      http://192.168.1.20:8080/play
Big screen:  http://localhost:8080/screen  (on this computer, so it stays awake; elsewhere http://192.168.1.20:8080/screen)
Host:        http://192.168.1.20:8080/host#<key>
Host key:    <key>
```

1. Öppna **Big screen** på datorn som är kopplad till TV:n. Klicka en gång för att slå på ljudet och tryck F för
   helskärm. På `localhost` håller sidan skärmen vaken under hela spelet. Webbläsare tillåter det bara där eller på
   https, så på en annan adress kan skärmen somna. Startrutan säger om berättarrösten är på. Tryck **R** för att
   stänga av eller slå på den. Den använder Macens svenska röst Alva. Den låter bättre om du laddar ner
   "Alva (Premium)" (eller "Alva (Förbättrad)") under Systeminställningar → Hjälpmedel → Uppläst innehåll →
   Systemröst → Hantera röster, och starta sedan om webbläsaren. Siris röster går inte att använda i en webbläsare.
   Kugghjulet nere till höger (eller **S**) öppnar inställningarna: berättaren av eller på, berättaren på svenska
   eller engelska, och ljudeffekterna av eller på. Valen sparas i webbläsaren. Resten av storskärmen är på svenska.
2. Alla skannar QR-koden, väljer vem de är (om `personas.json` finns, annars skriver de ett namn) och väljer en
   animerad julfigur (tomten, Rudolf, pepparkakan…) eller tar en selfie. På selfien går det att lägga klistermärken
   och ett färgfilter. Paketfotona skickas som de är.
3. När alla är med trycker någon på **Starta spelet** på sin mobil.

**Provspela med en mobil:** öppna `/play?seat=2`, `/play?seat=3` och så vidare i flikar på datorn. Varje flik blir
en egen spelare, så en hel omgång går att prova med en dator och en mobil.

**Inga frågor två gånger:** spelet minns varje fråga, scenuppgift och djur som har ställts, även i provomgångar, i
`asked-questions.json` bredvid `server.py`. Nya omgångar hoppar över dem tills en bank är slut, och då börjar den
om. Vill du att spelet glömmer allt tar du bort filen. Den committas aldrig.

**Host**-sidan behövs inte för att spela. Den är en nödutgång om något krånglar, till exempel en mobil som dör mitt i
en duell, och nyckeln är bara din.

## Personas: vilka som är med

Skapa `personas.json` bredvid `server.py`, med `personas.example.json` som mall. Filen committas aldrig (den står i
`.gitignore`), eftersom den handlar om riktiga personer och forken är publik. Utan filen väljer alla sitt eget namn.

- **`personas`**: en per person, med `good_at`, `bad_at` och `facts` (`job` och `tagline` går att fylla i men visas
  inte). `facts` är korta fakta i stil med en TV-show, gärna med en kommentar inom parentes: "Singel (guldmunk som
  lever i celibat)". Skriv gärna sex till tio per person. Storskärmen visar tre av dem när personen hamnar i en duell,
  nya tre varje gång. Utan `facts` visar den "Grym på …" och "Sämst på …" i stället. `cant_pick` är ett handikapp: dueller personen inte får välja, eftersom de skulle vinna dem för
  lätt. Möjliga dueller: `trivia`, `nintendo`, `makeup_and_series`, `about_us`, `maths`, `guesstimate`, `reaction`, `rps`, `fifty_fifty`, `stage`.
- **`about_us`**: frågor till duellen **Känner du familjen?**, där svaret är en av er (`answer` är personens `id`).
  Är det sanna svaret ingen av er skriver du `"answer": "ingen"`. **Ingen av oss** finns alltid med som alternativ,
  så det avslöjar inget. Frågor om en av duellanterna själva dras bara om inga andra finns kvar.
- **`fifty_fifty`** och **`tasks`** (valfria): egna 50/50-påståenden och scenuppgifter, utöver de vanliga.

Terminalen skriver ut vilka personas den hittade när servern startar.

For a clean game, `./fresh-start.sh` moves the previous game to a `backup-<date>-data/` folder and starts an empty
one. Nothing is deleted.

Settings, all optional, as environment variables:

| Variable | What it does | Default |
|---|---|---|
| `SANTA_PORT` | The port to serve on | `8080` |
| `SANTA_HOST_KEY` | The admin key | random each start |
| `SANTA_PUBLIC_URL` | The address phones use, if the guessed Wi-Fi address is wrong | `http://<wifi address>:<port>` |
| `SANTA_DATA` | Where the game and the photos are saved | `data/` |
| `SANTA_QUICK` | `0` turns off the snabbfrågor between duels | on |

## Så går spelet till

1. **Turer.** Turordningen lottas vid start. När det är din tur öppnar du ett paket inför alla och fotar det med
   mobilen. Fotot är paketet från och med då. Varje paket får ett slumpat smeknamn, till exempel "Det som mest är tejp"
   eller "Det tomten ångrar", som inte behöver stämma med vad det är.
2. **Stölder.** Alla har **2 stöldförsök** under hela spelet, och de kan användas när som helst på vilket paket som
   helst. Ett försök är förbrukat när stölden startar, vinst eller förlust. En stöld i taget, och turerna väntar.
3. **Låsta paket.** Ett paket som har stulits 2 gånger är låst och kan inte stjälas igen.
4. **Dueller.** Försvararen öppnar en lucka i duellkalendern på sin mobil när animationen är slut:
   - **Trivia:** flerval på mobilen. Snabbast rätt svar tar ronden. På alla frågor (trivia, familjen, matte) går det
     att **passa**: passar bara du räknas det som fel svar, passar ni båda kommer en ny fråga och ronden räknas inte.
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
5. **Superkrafter.** Alla får en hemlig superkraft när spelet startar och kan använda den en gång. Storskärmen
   basunerar ut det när någon gör det.
   - **Sköld:** stoppa en stöld av ditt paket innan duellen. Stöldförsöket är ändå förbrukat.
   - **Frys:** valfritt paket kan inte stjälas förrän två stölder till är avgjorda.
   - **Fusklapp:** i en flervalsfråga i din duell försvinner två fel svar, bara för dig.
   - **Revansch:** förlorade du en duell? Kräv omspel innan paketen flyttas. Varje duell kan spelas om en gång.
   - **Utmanarens val:** när du stjäl väljer du duell i stället för försvararen.
   - **Julkaos:** alla paket blandas mellan alla som har ett. Låsta och frysta paket ligger kvar.
   - **Byteshandel:** byt paket mellan två andra spelare.
6. **En vunnen stöld** byter paketen. Om den som stal inte hade något paket än tar försvararen dennes plats i kön.
7. **Stilpoäng och priser.** Utöver paketen samlar alla stilpoäng: lyckad stöld 2, försvarat paket 2, hämnd (att sno
   tillbaka sitt eget paket) 3 extra, en sköld som studsar 1, varje röst i en scenduell 1, en reaktion under 250 ms 1,
   och tre vunna dueller i rad (hattrick) 3. Rätt satsning ger 1. Efter varannan duell kommer en **snabbfråga** som
   alla svarar på i mobilen inom 20 sekunder: rätt svar ger 1, och den som är först med rätt svar får 1 till. TV:n visar topplistan under spelet och en banner vid
   hämnd och hattrick. På slutskärmen delas priserna ut: flest stilpoäng, Kvällens tjuv, Mest girig, Största offret,
   Försvarsmuren, Kvällens skådespelare, Snabbast i stan, Hämnaren, Kvällens orakel, Satsade på fel häst,
   Snabbtänkt och Pacifisten.
8. **Satsa på duellen.** De som inte är med i en duell satsar på mobilen på vem som vinner, en gång per duell och
   tills första ronden är avgjord. Vem man satsat på är hemligt tills satsningen stänger. I 50/50 och scendueller
   dömer ni själva, så där går det inte att satsa, och satsningar som gjordes innan duellen valdes räknas inte.
9. **Reaktioner.** Längst ner på mobilen finns knappar med emojis som flyger upp över storskärmen med ditt namn
   under. De två som duellerar har inte knapparna, eftersom de behöver tummarna till svaren.
10. **Slutet.** När sista paketet är öppnat blir det automatiskt sista chansen. Den som inte vill stjäla mer trycker
    **Jag är klar**. När ingen har några stölder kvar slutar spelet, och storskärmen visar vem som går hem med vad.
11. **Kvällens bild.** På slutskärmen sparar **B** (eller knappen) en bild av hela kvällen: vem som fick vad,
    stilpoängen och priserna. På mobilen trycker man **Skapa bilden** och håller sedan fingret på bilden för att
    spara den.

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

The banks are in Swedish. The answers were checked before the 22 December förjul, but read through the ones you use.

## Tests

```sh
uv run pytest
```

`tests/test_screen_fits.py` plays a game in headless Chrome and checks that nothing on the big screen reaches past the
window or is cut off, in every phase and on a 16:9, a 16:10 and a MacBook screen. Without Chrome it is skipped.

## Notes

- The fonts come from Google Fonts. Without internet the pages fall back to system fonts and still work.
- Photos and selfies stay on the laptop, in `data/photos/`. They are not in this repository and never leave the
  local network.

## Licence

MIT. See `LICENSE`.
