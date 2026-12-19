/* The big screen's narrator: a voice that says what just happened, plainly, and then makes a dry remark.
   - Swedish or English, picked in the big screen's settings and remembered. Each language has its own lines and is
     read only by a natural voice of that language; Swedish read by an English voice is worse than silence.
   - The browser's own speech: no network and no files.
   - The remarks tease the situation, never a person: names are filled in, but no line is about someone's looks,
     brains or habits.
   - R on the big screen turns it on and off; the choice is remembered.
   Narrator.say(event, words) picks one line at random. Narrator.sayDuel(category, words) names the duel first. */
(() => {
const STORE_KEY = 'secret-santa-narrator-off';
const LANGUAGE_KEY = 'secret-santa-narrator-language';
const VOICE_KEY = 'secret-santa-narrator-voice-';   // + the language: the voice picked in the settings
const canSpeak = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
const MOST_LINES_WAITING = 2;   // a busy moment drops lines rather than talking a minute behind the game

const SWEDISH = {
  soundOn: [
    'Ljudet är på. Jag ser allt, och jag tänker kommentera allt.',
    'Hej, jag är kvällens berättare. Ni kommer att ångra att ni slog på ljudet.',
    'Ljudet funkar. Lätt som en plätt. Det svåra blir att vara snälla mot varandra.',
  ],
  gameStarts: [
    'Välkomna till årets förjul! Gott om paket, ont om julanda.',
    'Nu är spelet igång. Kom ihåg att det bara är prylar. Fina, dyra prylar.',
    'Nu kör vi! Var snälla mot varandra. I alla fall i början.',
  ],
  unwrapped: [
    '{name} öppnar {gift}. Alla säger: åh, vad fint! Oavsett vad det är.',
    '{name} har öppnat {gift}. Fäst dig inte för mycket vid det.',
    '{gift} är öppnat. Det får säkert stanna där det är. Helt säkert.',
    '{name} har fått ett paket. Hur länge är en annan femma.',
  ],
  stealStarts: [
    '{stealer} vill ha {owner}s paket. Där rök julfriden.',
    '{stealer} försöker sno paketet från {owner}. Det är ju det julen handlar om.',
    'Stöld! {stealer} mot {owner}. Tomten skriver upp det här.',
    '{stealer} har siktat in sig på {owner}s paket. Ja, ja, familjen alltså.',
  ],
  stealerWins: [
    '{stealer} tar paketet. {owner}, det var ändå inte din stil.',
    '{stealer} vinner. God jul, {owner}.',
    'Paketet byter ägare. {owner} får hålla till godo med julandan.',
    '{stealer} vinner duellen. {owner}, försök se glad ut för {stealer}s skull.',
  ],
  ownerDefends: [
    '{owner} behåller paketet. {stealer} får gå tomhänt därifrån.',
    'Försvaret höll. Bra försök, {stealer}.',
    '{owner} vinner. {stealer}, det viktigaste är att vara med. Påstås det.',
    'Paketet stannar hos {owner}. Rättvisan segrade. Den här gången.',
  ],
  power: [
    '{name} använder {power}. Fusk? Nej då, en superkraft.',
    '{name} spelar ut {power}. Mycket sportsligt.',
    'Superkraft! {name} använder {power}. Det hade ingen räknat med.',
  ],
  locked: [
    '{gift} är låst. Inga fler försök. Grattis, {holder}.',
    '{gift} har stulits två gånger och är nu låst. {holder} får behålla det. På riktigt den här gången.',
  ],
  lastCall: [
    'Alla paket är öppnade. Nu får vi se vilka ni verkligen är.',
    'Sista chansen att stjäla. Ingen dömer er. Eller jo, alla gör det.',
    'Alla paket är öppnade. Nu släpper vi girigheten fri.',
  ],
  quickOpens: [
    'Snabbfråga! Alla svarar på mobilen. Ni har tjugo sekunder.',
    'Dags för en snabbfråga. Alla är med, och rätt svar ger stilpoäng.',
    'Snabbfråga till alla. Tjugo sekunder, sedan är det för sent.',
  ],
  quickFirst: [
    '{name} var först med rätt svar. Försök se ödmjuk ut.',
    'Rätt och snabbast: {name}. Ni andra får öva till nästa gång.',
    '{name} tar det. Tummen satt där den skulle.',
  ],
  quickNobody: [
    'Ingen hade rätt. Svaret stod på skärmen hela tiden.',
    'Noll rätt. Vi går vidare och låtsas att det aldrig hände.',
  ],
  saidDone: [
    '{name} stjäl inte mer. Ett ovanligt fall av julanda.',
    '{name} är klar. Nöjd, eller bara rädd?',
    '{name} har slutat stjäla. Eller blivit vuxen. Svårt att säga.',
  ],
  revenge: [
    'Hämnd! {name} tar tillbaka sitt paket. Det här kommer det att pratas om i flera år.',
    'Hämnd! {name} fick tillbaka sitt eget paket. Det var bara utlånat.',
  ],
  hattrick: [
    'Hattrick! {name} har vunnit tre dueller i rad. Någon måste stoppa hen.',
    'Tre raka vinster för {name}. Det här börjar bli lite pinsamt för er andra.',
  ],
  ended: [
    'Det var allt för i år. Inga relationer kom till skada. Tror vi.',
    'Spelet är slut. Öppet köp gäller inte. Det finns inga kvitton.',
    'Tack för i år. Vi ses nästa jul. Kanske.',
  ],
};

const ENGLISH = {
  soundOn: [
    "Sound's on. I see everything, and I've got opinions.",
    "Hi, I'm your narrator tonight. You'll regret turning the sound on.",
    "Sound works. Easy peasy lemon squeezy. The hard part is being nice to each other.",
  ],
  gameStarts: [
    "Welcome to this year's Christmas party! Plenty of presents, not much Christmas spirit.",
    "Game on. Remember, it's only stuff. Nice, expensive stuff.",
    "Here we go! Be nice to each other. At least to begin with.",
  ],
  unwrapped: [
    "{name} opens {gift}. Everybody say: oh, how lovely! Whatever it is.",
    "{name} has opened {gift}. Don't get too attached.",
    "{gift} is open. I'm sure it'll stay right where it is. Absolutely sure.",
    "{name} has a present. For how long is another story.",
  ],
  stealStarts: [
    "{stealer} wants {owner}'s present. So much for peace on earth.",
    "{stealer} is out to nick {owner}'s present. That's what Christmas is all about.",
    "Robbery! {stealer} versus {owner}. Santa's making a list.",
    "{stealer} has their eye on {owner}'s present. Families, eh?",
  ],
  stealerWins: [
    "{stealer} takes the present. {owner}, it wasn't really you anyway.",
    "{stealer} wins. Merry Christmas, {owner}.",
    "The present changes hands. {owner} will have to make do with the Christmas spirit.",
    "{stealer} wins the duel. {owner}, try to look happy for them.",
  ],
  ownerDefends: [
    "{owner} keeps the present. {stealer} walks away empty-handed.",
    "The defence holds. Nice try, {stealer}.",
    "{owner} wins. {stealer}, it's the taking part that counts. Apparently.",
    "The present stays with {owner}. Justice wins. This time.",
  ],
  power: [
    "{name} uses {power}. Cheating? Not at all. It's a superpower.",
    "{name} plays {power}. Very sporting.",
    "Superpower! {name} uses {power}. Nobody saw that coming.",
  ],
  locked: [
    "{gift} is locked. No more attempts. Congratulations, {holder}.",
    "{gift} has been stolen twice and is now locked. {holder} gets to keep it. For real this time.",
  ],
  lastCall: [
    "Every present is open. Now we'll see who you really are.",
    "Last chance to steal. Nobody's judging. Well, everybody is.",
    "All the presents are out. Let the greed begin.",
  ],
  quickOpens: [
    "Quick question! Everyone answers on their phone. You have twenty seconds.",
    "Time for a quick question. Everyone plays, and a right answer is worth style points.",
    "A quick question for everyone. Twenty seconds, then it's too late.",
  ],
  quickFirst: [
    "{name} was first with the right answer. Try to look humble.",
    "Right, and fastest: {name}. The rest of you can practise.",
    "{name} takes it. That thumb knew where to go.",
  ],
  quickNobody: [
    "Nobody got it. The answer was on the screen the whole time.",
    "Zero right. Let's move on and pretend that never happened.",
  ],
  saidDone: [
    "{name} is done stealing. A rare case of Christmas spirit.",
    "{name} is done. Happy, or just scared?",
    "{name} has given up stealing. Or grown up. Hard to tell.",
  ],
  revenge: [
    "Revenge! {name} takes back their own present. This will be talked about for years.",
    "Revenge! {name} got their own present back. It was only on loan.",
  ],
  hattrick: [
    "Hat trick! {name} has won three duels in a row. Somebody stop them.",
    "Three in a row for {name}. This is getting a bit awkward for the rest of you.",
  ],
  ended: [
    "That's all for this year. No relationships were harmed. We think.",
    "Game over. No refunds. There are no receipts.",
    "Thanks for this year. See you next Christmas. Maybe.",
  ],
};

/* How each duel is said, and a remark on it */
const SWEDISH_DUELS = {
  trivia: ['trivia', ['Gissa med självförtroende, det brukar funka.', 'Lycka till. Det behöver ni.']],
  nintendo: ['Nintendo', ['Här står mycket prestige på spel.', 'Någon har tränat inför det här hela livet.']],
  makeup_and_series: ['smink och serier', ['Alla timmar framför Netflix lönar sig äntligen.', 'Nu blir det vetenskap på hög nivå.']],
  about_us: ['känner du familjen', ['Det här kan bli pinsamt.', 'Nu får vi se vem som faktiskt lyssnar vid middagarna.']],
  maths: ['matte', ['Fram med fingrarna.', 'Huvudräkning. Det här kommer att göra ont.']],
  guesstimate: ['gissa siffran', ['Ingen vet, men alla låtsas.', 'Gissa friskt!']],
  reaction: ['reaktionstest', ['Ställ ifrån er glöggen.', 'Snabbast vinner. Glöggen kan vänta.']],
  rps: ['sten, sax, påse', ['Ren skicklighet. Ingen tur alls.', 'Strategi på högsta nivå.']],
  fifty_fifty: ['femtio femtio', ['Nu blir det personligt.', 'Ni andra dömer. Helt opartiskt, förstås.']],
  stage: ['scenduell', ['Här ryker all värdighet.', 'Fram med mobilerna, det här måste filmas.']],
};
const ENGLISH_DUELS = {
  trivia: ['trivia', ['Guess with confidence. It usually works.', "Good luck. You'll need it."]],
  nintendo: ['Nintendo', ['A lot of pride on the line here.', 'Someone has trained their whole life for this.']],
  makeup_and_series: ['make-up and TV series', ['All those hours of Netflix finally pay off.', 'This is going to be highly scientific.']],
  about_us: ['know your family', ['This could get awkward.', "Now we'll find out who actually listens at dinner."]],
  maths: ['maths', ['Fingers at the ready.', 'Mental arithmetic. This is going to hurt.']],
  guesstimate: ['guess the number', ['Nobody knows. Everybody pretends.', 'Go big or go home.']],
  reaction: ['a reaction test', ['Put down the mulled wine.', 'Fastest wins. The mulled wine can wait.']],
  rps: ['rock, paper, scissors', ['Pure skill. No luck involved whatsoever.', 'Strategy at the highest level.']],
  fifty_fifty: ['fifty-fifty', ['Now it gets personal.', 'The rest of you judge. Completely impartially, of course.']],
  stage: ['a stage duel', ['Dignity leaves the building.', 'Phones out. This needs filming.']],
};

/* Each language: its lines, its duels, how a duel is announced, and which voices may read it, best first */
const named = (v, pattern) => pattern.test(v.name) || pattern.test(v.voiceURI || '');
const LANGUAGES = {
  sv: {
    name: 'Svenska', code: 'sv-SE', lines: SWEDISH, duels: SWEDISH_DUELS,
    announce: (picker, duel) => `${picker} väljer ${duel}.`,
    /* Apple's natural Swedish voices. Never the novelty voices (Eddy, Grandma, Rocko…), which sound like a robot
       from 1990: if none of these is here, the narrator stays quiet. */
    voices: [
      v => named(v, /alva/i) && named(v, /premium/i),
      v => named(v, /alva/i) && named(v, /förbättrad|enhanced/i),
      v => named(v, /premium|förbättrad|enhanced/i),
      v => named(v, /alva/i),
      v => named(v, /oskar|klara/i),
    ],
  },
  en: {
    name: 'English', code: 'en-GB', lines: ENGLISH, duels: ENGLISH_DUELS,
    announce: (picker, duel) => `${picker} picks ${duel}.`,
    voices: [
      v => named(v, /premium/i),
      v => named(v, /förbättrad|enhanced/i),
      /* by name, since the joke voices' names are translated (Bjällror, Narr…) and cannot be ruled out one by one */
      v => named(v, /^(Serena|Daniel|Kate|Oliver|Jamie|Arthur|Martha|Stephanie|Moira|Fiona|Tessa|Karen|Lee|Matilda|Catherine|Gordon|Rishi|Isha|Sangeeta|Veena|Samantha|Ava|Allison|Susan|Tom|Evan|Nathan|Joelle|Noelle|Zoe|Alex|Aaron|Nicky)\b/),
      v => named(v, /Google (UK|US) English/),
    ],
  },
};
const speaks = (v, language) => (v.lang || '').toLowerCase().replace('_', '-').startsWith(language);

let switchedOff = false, language = 'sv';
try {
  switchedOff = localStorage.getItem(STORE_KEY) === '1';
  if (LANGUAGES[localStorage.getItem(LANGUAGE_KEY)]) language = localStorage.getItem(LANGUAGE_KEY);
} catch (e) {}
const spoken = () => LANGUAGES[language];
let voice = null, waiting = 0;
const silentVoices = new Set();   // voices that never started a line here: Safari lists voices it cannot speak with
const listeners = [];

/* The good voices of the language that work here, best first, each name once. Only these can be picked. */
function goodVoices(){
  const candidates = speechSynthesis.getVoices().filter(v => speaks(v, language) && !silentVoices.has(v.name));
  const ranked = spoken().voices.flatMap(fits => candidates.filter(fits));
  return ranked.filter((v, i) => ranked.findIndex(other => other.name === v.name) === i);
}
function pickedVoiceName(){
  try { return localStorage.getItem(VOICE_KEY + language); } catch (e) { return null; }
}
function pickVoice(){
  const good = goodVoices();
  voice = good.find(v => v.name === pickedVoiceName()) || good[0] || null;
  listeners.forEach(tell => tell());
}
if (canSpeak) {
  pickVoice();
  speechSynthesis.addEventListener ? speechSynthesis.addEventListener('voiceschanged', pickVoice) : (speechSynthesis.onvoiceschanged = pickVoice);
}

/* Swedish genitive: Linus paket, Max paket, Nikos paket. A name ending in s, x or z takes no extra s. */
const genitive = name => /[sxz]$/i.test(name) ? name : name + 's';
const pick = lines => lines[Math.floor(Math.random() * lines.length)];
/* {owner} is the name; {owner}s is its Swedish genitive. The English lines never use it. */
const fill = (line, words) => line.replace(/\{(\w+)\}(s\b)?/g, (_, key, possessive) => possessive ? genitive(String(words[key] ?? '')) : (words[key] ?? ''));

/* Says one line now. If the voice has not started within a few seconds, or fails, it is put aside for the evening and
   the line is said once more with the next voice of the language. */
const SECONDS_TO_START = 6;   // a premium voice can take a few seconds to load the first time
function sayNow(text, finished = () => {}, isARetry = false){
  const line = new SpeechSynthesisUtterance(text);
  const triedVoice = voice;
  if (triedVoice) { line.voice = triedVoice; line.lang = triedVoice.lang; } else { line.lang = spoken().code; }
  line.rate = 1.03; line.pitch = 1;
  let started = false, over = false;
  const end = () => { if (!over) { over = true; finished(); } };
  const giveUpOnThisVoice = () => {
    if (started || over) return;
    over = true;
    speechSynthesis.cancel();
    if (triedVoice) { silentVoices.add(triedVoice.name); pickVoice(); }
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
    if (voice) return sayNow(pick(spoken().lines.soundOn));
    const silentUnlock = new SpeechSynthesisUtterance(' ');   // no good voice yet: unlock speech without a robot saying hello
    silentUnlock.volume = 0;
    speechSynthesis.speak(silentUnlock);
  },
  say(event, words = {}, delayMs = 0){
    const lines = spoken().lines[event];
    if (lines) speak(fill(pick(lines), words), delayMs);
  },
  sayDuel(category, words = {}){
    const known = spoken().duels[category];
    if (known) speak(`${spoken().announce(words.picker, known[0])} ${pick(known[1])}`);
  },
  toggle(){ return this.setOn(switchedOff); },
  setOn(on){
    switchedOff = !on;
    try { localStorage.setItem(STORE_KEY, switchedOff ? '1' : '0'); } catch (e) {}
    if (switchedOff && canSpeak) { speechSynthesis.cancel(); waiting = 0; }
    listeners.forEach(tell => tell());
    return !switchedOff;
  },
  isOn(){ return !switchedOff; },
  languages(){ return Object.entries(LANGUAGES).map(([code, l]) => ({code, name: l.name})); },
  language(){ return language; },
  setLanguage(code){
    if (!LANGUAGES[code]) return;
    language = code;
    try { localStorage.setItem(LANGUAGE_KEY, code); } catch (e) {}
    if (canSpeak) { speechSynthesis.cancel(); waiting = 0; pickVoice(); }
  },
  /* the voices the settings offer for the language, with where they are from, in Swedish */
  voices(){
    if (!canSpeak) return [];
    const regions = typeof Intl.DisplayNames === 'function' ? new Intl.DisplayNames(['sv'], {type: 'region'}) : null;
    const regionOf = v => {
      const code = (v.lang || '').replace('_', '-').split('-')[1];
      try { return code && regions ? regions.of(code.toUpperCase()) : ''; } catch (e) { return ''; }
    };
    return goodVoices().map(v => ({name: v.name, region: regionOf(v), chosen: Boolean(voice) && voice.name === v.name}));
  },
  setVoice(name){
    try { localStorage.setItem(VOICE_KEY + language, name); } catch (e) {}
    if (canSpeak) { speechSynthesis.cancel(); waiting = 0; pickVoice(); }
  },
  /* says hello in the chosen voice now: from a click, so Safari lets it talk */
  test(){ if (canSpeak && voice && !switchedOff) sayNow(pick(spoken().lines.soundOn)); },
  /* what the start overlay and the settings say about the voice, in Swedish like the rest of the screen */
  status(){
    if (!canSpeak || !voice) return {on: false, text: `Ingen bra röst på ${spoken().name.toLowerCase()} finns i den här webbläsaren, så berättaren är tyst. Prova Chrome.`};
    return switchedOff ? {on: false, text: `Berättarrösten (${voice.name}) är avstängd. Tryck R för att slå på den.`}
      : {on: true, text: `Berättarrösten (${voice.name}) är på. Tryck R för att stänga av den.`};
  },
  onChange(tell){ listeners.push(tell); },
};
})();
