/* The big screen's narrator: a Swedish voice that says what just happened, plainly, and then makes a dry remark.
   - The browser's own speech: no network and no files. Only a Swedish voice is used; Swedish read by an English
     voice is worse than silence.
   - The remarks tease the situation, never a person: names are filled in, but no line is about someone's looks,
     brains or habits.
   - R on the big screen turns it on and off; the choice is remembered.
   Narrator.say(event, words) picks one line at random. Narrator.sayDuel(category, words) names the duel first. */
(() => {
const STORE_KEY = 'secret-santa-narrator-off';
const canSpeak = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
const MOST_LINES_WAITING = 2;   // a busy moment drops lines rather than talking a minute behind the game

const LINES = {
  soundOn: [
    'Ljudet är på. Jag ser allt, och jag kommer att kommentera det.',
    'Hej. Jag är kvällens berättare. Ni kommer att ångra att ni slog på ljudet.',
    'Ljudet funkar. Det var det enkla. Nu kommer det svåra: att vara snälla mot varandra.',
  ],
  gameStarts: [
    'Välkomna till årets förjul. Paketen är många. Julandan är begränsad.',
    'Spelet har börjat. Kom ihåg att det bara är saker. Fina, dyra saker.',
    'Nu kör vi. Var snälla mot varandra. Åtminstone i början.',
  ],
  unwrapped: [
    '{name} öppnar {gift}. Säg åh, vad fint. Oavsett vad det är.',
    '{name} har öppnat {gift}. Bli inte för fäst vid det.',
    '{gift} är öppnat. Det kommer säkert få stanna där. Säkert.',
    '{name} har ett paket. Hur länge, är en annan fråga.',
  ],
  stealStarts: [
    '{stealer} vill ha {owner}s paket. Så mycket för julfriden.',
    '{stealer} försöker ta paketet från {owner}. Det är ju det julen handlar om.',
    'Stöld! {stealer} mot {owner}. Tomten antecknar.',
    '{stealer} har siktet inställt på {owner}s paket. Familj, alltså.',
  ],
  stealerWins: [
    '{stealer} tar paketet. {owner}, det var ändå inte din färg.',
    '{stealer} vinner. God jul, {owner}.',
    'Paketet byter ägare. {owner} får hålla till godo med julandan.',
    '{stealer} vinner duellen. {owner}, försök se glad ut för {stealer}s skull.',
  ],
  ownerDefends: [
    '{owner} behåller paketet. {stealer} går tomhänt därifrån.',
    'Försvaret håller. Snyggt försök, {stealer}.',
    '{owner} vinner. {stealer}, det viktiga är att vara med. Sägs det.',
    'Paketet stannar hos {owner}. Rättvisan segrade. Den här gången.',
  ],
  power: [
    '{name} använder {power}. Fusk? Nej då, en superkraft.',
    '{name} spelar ut {power}. Väldigt sportsligt.',
    'Superkraft! {name} använder {power}. Det här såg ingen komma.',
  ],
  locked: [
    '{gift} är låst. Inga fler försök. Grattis, {holder}.',
    '{gift} har stulits två gånger och är nu låst. {holder} får behålla det. På riktigt den här gången.',
  ],
  lastCall: [
    'Alla paket är öppnade. Nu visar vi vilka vi verkligen är.',
    'Sista chansen att stjäla. Ingen dömer er. Jo, alla gör det.',
    'Alla paket är ute. Låt girigheten börja.',
  ],
  saidDone: [
    '{name} stjäl inte mer. Ett ovanligt fall av julanda.',
    '{name} är klar. Nöjd, eller bara rädd?',
    '{name} har gett upp stölderna. Eller vuxit upp. Svårt att säga.',
  ],
  revenge: [
    'Hämnd! {name} tar tillbaka sitt paket. Det här kommer att diskuteras i flera år.',
    'Hämnd! {name} fick tillbaka sitt eget paket. Det var bara utlånat.',
  ],
  hattrick: [
    'Hattrick! {name} har vunnit tre dueller i rad. Någon måste stoppa hen.',
    'Tre raka vinster för {name}. Det här börjar bli lite pinsamt för er andra.',
  ],
  ended: [
    'Det var allt för i år. Inga vänskaper förstördes. Tror vi.',
    'Spelet är slut. Byten görs inte. Det finns inga kvitton.',
    'Tack för i år. Vi ses nästa jul. Kanske.',
  ],
};

/* How each duel is said, and a remark on it */
const DUELS = {
  trivia: ['trivia', ['Gissa med självförtroende, det brukar funka.', 'Lycka till. Ni kommer att behöva det.']],
  nintendo: ['Nintendo', ['Här finns det mycket stolthet att förlora.', 'Någon har förberett sig hela livet för det här.']],
  makeup_and_series: ['smink och serier', ['Alla timmar framför Netflix lönar sig äntligen.', 'Det här blir djupt vetenskapligt.']],
  about_us: ['känner du familjen', ['Det här kan bli obekvämt.', 'Nu får vi se vem som lyssnar på middagarna.']],
  maths: ['matte', ['Ta fram fingrarna.', 'Huvudräkning. Det kommer att göra ont.']],
  guesstimate: ['gissa siffran', ['Ingen vet. Alla låtsas.', 'Gissa högt. Gissa stolt.']],
  reaction: ['reaktionstest', ['Lägg ifrån er glöggen.', 'Snabbast vinner. Glöggen kan vänta.']],
  rps: ['sten, sax, påse', ['Ren skicklighet. Inte alls tur.', 'Strategi på högsta nivå.']],
  fifty_fifty: ['femtio femtio', ['Nu blir det personligt.', 'Ni andra dömer. Helt opartiskt, förstås.']],
  stage: ['scenduell', ['Ingen värdighet kvar efter det här.', 'Mobilerna fram. Det här ska filmas.']],
};

let switchedOff = false;
try { switchedOff = localStorage.getItem(STORE_KEY) === '1'; } catch (e) {}
let voice = null, waiting = 0;
const silentVoices = new Set();   // voices that never started a line here: Safari lists voices it cannot speak with
const listeners = [];

function pickSwedishVoice(){
  const swedish = speechSynthesis.getVoices().filter(v => (v.lang || '').toLowerCase().replace('_', '-').startsWith('sv') && !silentVoices.has(v.name));
  const named = (v, pattern) => pattern.test(v.name) || pattern.test(v.voiceURI || '');
  /* Apple's natural Swedish voices, best first. Never the novelty voices (Eddy, Grandma, Rocko…), which sound
     like a robot from 1990: if none of these is here, the narrator stays quiet. */
  const ranked = [
    v => named(v, /alva/i) && named(v, /premium/i),
    v => named(v, /alva/i) && named(v, /förbättrad|enhanced/i),
    v => named(v, /premium|förbättrad|enhanced/i),
    v => named(v, /alva/i),
    v => named(v, /oskar|klara/i),
  ];
  voice = ranked.map(fits => swedish.find(fits)).find(Boolean) || null;
  listeners.forEach(tell => tell());
}
if (canSpeak) {
  pickSwedishVoice();
  speechSynthesis.addEventListener ? speechSynthesis.addEventListener('voiceschanged', pickSwedishVoice) : (speechSynthesis.onvoiceschanged = pickSwedishVoice);
}

/* Swedish genitive: Linus paket, Max paket, Nikos paket. A name ending in s, x or z takes no extra s. */
const genitive = name => /[sxz]$/i.test(name) ? name : name + 's';
const pick = lines => lines[Math.floor(Math.random() * lines.length)];
/* {owner} is the name; {owner}s is its genitive */
const fill = (line, words) => line.replace(/\{(\w+)\}(s\b)?/g, (_, key, possessive) => possessive ? genitive(String(words[key] ?? '')) : (words[key] ?? ''));

/* Says one line now. If the voice has not started within a few seconds, or fails, it is put aside for the evening and
   the line is said once more with the next Swedish voice. */
const SECONDS_TO_START = 6;   // a premium voice can take a few seconds to load the first time
function sayNow(text, finished = () => {}, isARetry = false){
  const line = new SpeechSynthesisUtterance(text);
  const triedVoice = voice;
  if (triedVoice) { line.voice = triedVoice; line.lang = triedVoice.lang; } else { line.lang = 'sv-SE'; }
  line.rate = 1.03; line.pitch = 1;
  let started = false, over = false;
  const end = () => { if (!over) { over = true; finished(); } };
  const giveUpOnThisVoice = () => {
    if (started || over) return;
    over = true;
    speechSynthesis.cancel();
    if (triedVoice) { silentVoices.add(triedVoice.name); pickSwedishVoice(); }
    if (isARetry) return finished();
    sayNow(text, finished, true);
  };
  line.onstart = () => { started = true; };
  line.onend = end;
  line.onerror = () => started ? end() : giveUpOnThisVoice();
  speechSynthesis.speak(line);
  setTimeout(giveUpOnThisVoice, SECONDS_TO_START * 1000);
}

function speak(text, delayMs = 0){
  const isSilent = !canSpeak || switchedOff || !voice;
  if (isSilent || waiting >= MOST_LINES_WAITING) return;
  waiting += 1;
  const done = () => { waiting = Math.max(0, waiting - 1); };
  setTimeout(() => switchedOff ? done() : sayNow(text, done), Math.max(0, delayMs));
}

window.Narrator = {
  /* Safari speaks only if the first line starts inside a click, so the start overlay's click says hello at once */
  wakeUp(){
    if (!canSpeak || switchedOff) return;
    if (voice) return sayNow(pick(LINES.soundOn));
    const silentUnlock = new SpeechSynthesisUtterance(' ');   // no good voice yet: unlock speech without a robot saying hello
    silentUnlock.volume = 0;
    speechSynthesis.speak(silentUnlock);
  },
  say(event, words = {}, delayMs = 0){ if (LINES[event]) speak(fill(pick(LINES[event]), words), delayMs); },
  sayDuel(category, words = {}){
    const known = DUELS[category];
    if (known) speak(`${words.picker} väljer ${known[0]}. ${pick(known[1])}`);
  },
  toggle(){
    switchedOff = !switchedOff;
    try { localStorage.setItem(STORE_KEY, switchedOff ? '1' : '0'); } catch (e) {}
    if (switchedOff && canSpeak) { speechSynthesis.cancel(); waiting = 0; }
    listeners.forEach(tell => tell());
    return !switchedOff;
  },
  /* what the start overlay should say about the voice */
  status(){
    if (!canSpeak || !voice) return {on: false, text: 'Ingen bra svensk röst finns i den här webbläsaren, så berättaren är tyst. Prova Chrome.'};
    return switchedOff ? {on: false, text: `Berättarrösten (${voice.name}) är avstängd. Tryck R för att slå på den.`}
      : {on: true, text: `Berättarrösten (${voice.name}) är på. Tryck R för att stänga av den.`};
  },
  onChange(tell){ listeners.push(tell); },
};
})();
