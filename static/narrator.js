/* The big screen's narrator: a voice that says what just happened, plainly, and then makes a dry remark.
   - Swedish or English, picked in the big screen's settings and remembered. Each language has its own lines and is
     read only by a natural voice of that language; Swedish read by an English voice is worse than silence.
   - The browser's own speech: no network and no files.
   - The lines here tease the situation, never a person: names are filled in, but no line is about someone's looks,
     brains or habits. Remarks about the people playing are private: they live in family-lines.js, which is never
     committed, and are said in Swedish only. family-lines.example.js shows the shape.
   - R on the big screen turns it on and off; the choice is remembered.
   Narrator.say(event, words) picks one line at random, none twice until all of that moment's lines are said. Narrator.sayDuel(category, words) names the duel first. */
(() => {
const STORE_KEY = 'secret-santa-narrator-off';
const LANGUAGE_KEY = 'secret-santa-narrator-language';
const VOICE_KEY = 'secret-santa-narrator-voice-';   // + the language: the voice picked in the settings
const canSpeak = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
const MOST_LINES_WAITING = 2;   // a busy moment drops lines rather than talking a minute behind the game

const SWEDISH = {
  soundOn: [
    'Hej! Det är jag som pratar i kväll. Ni får stå ut.',
    'Ljudet är på. Jag tänker kommentera allt, och jag har hela kvällen på mig.',
    'Hör ni mig? Bra. Då kan ingen säga att de inte blev varnade.',
  ],
  gameStarts: [
    'Då kör vi! Regel ett: det är bara paket. Regel två: ingen kommer att minnas regel ett.',
    'Välkomna till förjulen! Krama varandra nu, medan ni fortfarande vill.',
    'Nu börjar det. Kom ihåg att ni ska fira jul ihop om några dagar.',
    'Då kör vi. I år går ingen hem med alla paket. Vi minns förra året.',
    'Då börjar vi. Alla är vänner just nu. Kom ihåg den känslan.',
  ],
  unwrapped: [
    '{name} öppnar {gift}. Kolla noga, det kan vara ditt om en stund.',
    '{name} har öppnat {gift}. Se glad ut, {name}, alla tittar.',
    '{gift} går till {name}. Än så länge.',
    '{name} fick {gift}. Säg åh, vad fint. Bra. En gång till, med känsla.',
    '{name} öppnar {gift}. Några här inne har redan bestämt sig för att de vill ha det.',
    '{name} öppnar {gift}. Det var precis vad du önskade dig. Säg det, i alla fall.',
    '{gift} hamnar hos {name}. Tills vidare. Allt i det här spelet är tills vidare.',
    '{name} får {gift}. Håll i det ordentligt. Med båda händerna.',
    '{name} har öppnat {gift}. Fäst dig inte för mycket vid det.',
  ],
  stealStarts: [
    '{stealer} vill ha {owner}s paket. Och ni som var så sams nyss.',
    'Stöld! {stealer} ger sig på {owner}. Det här avgörs i en duell.',
    '{stealer} har tittat på {owner}s paket hela kvällen. Nu händer det.',
    '{stealer} mot {owner}. Syskonkärlek, som vi säger.',
    '{stealer} reser sig och går mot {owner}. Det är inte för att säga hej.',
    '{stealer} mot {owner}. Det här kommer att tas upp på julafton.',
    'Stöld! {stealer} har bestämt sig. {owner} har inte riktigt fattat det än.',
    '{stealer} vill ha {owner}s paket. Fråga snällt? Nej, vi kör en duell.',
    '{stealer} har siktat in sig på {owner}s paket. Det var trevligt så länge det varade.',
  ],
  stealerWins: [
    '{stealer} tar paketet. {owner}, du får vara ledsen i tio sekunder. Sen kör vi vidare.',
    '{stealer} vinner, och paketet byter ägare. Kramas ni nu? Nej. Okej.',
    'Paketet går till {stealer}. {owner}, det där kommer du att ta upp varje jul framöver.',
    '{stealer} vann duellen. {owner}, du har fortfarande oss.',
    '{stealer} tar paketet. {owner}, säg grattis. Med munnen, inte med ögonen.',
    'Paketet byter ägare. {stealer} ser nöjd ut. {owner} ser ut som någon som planerar hämnd.',
    '{stealer} tar paketet. Det är inte stöld, det är reglerna. Nästan samma sak.',
    '{stealer} vann. {owner}, det finns fler paket. Andras.',
    '{stealer} tar paketet från {owner}. Det finns ingen ångerrätt i det här huset.',
  ],
  ownerDefends: [
    '{owner} behåller paketet. Bra försök, {stealer}, men nej.',
    'Försvaret höll! {stealer} går tillbaka till soffan utan paket.',
    '{owner} vinner. {stealer}, det var modigt. Det gick inte, men det var modigt.',
    'Paketet stannar hos {owner}. Ingen rör {owner}s grejer.',
    '{stealer} reser sig, går fram, och går tillbaka igen. Utan paket.',
    'Tillbaka till soffan, {stealer}. Paketet stannar där det är.',
    '{owner} vinner. {stealer}, ta en pepparkaka på vägen tillbaka till soffan.',
    '{stealer} kom för att hämta ett paket och går därifrån med tomma händer.',
    '{owner} behåller paketet. {stealer}, du fick i alla fall lite motion.',
    'Nej, {stealer}. {owner} släpper inte taget.',
  ],
  power: [
    '{name} använder {power}. Det är tillåtet. Det är inte snyggt, men det är tillåtet.',
    'Superkraft! {name} spelar ut {power}.',
    'Där kom {power}, från {name}. Den har legat och väntat hela kvällen.',
    '{name} spelar ut {power}. Ni andra får hitta på något eget.',
    '{name} använder {power}. Ingen tycker att det är rättvist, utom {name}.',
    '{power}! {name} har väntat på rätt läge. Eller bara tröttnat på att vänta.',
  ],
  locked: [
    '{gift} är låst. Det stannar hos {holder}, hur mycket ni än tjatar.',
    '{gift} har stulits två gånger och är nu låst. Grattis, {holder}. Du kan andas ut.',
    '{gift} är låst. {holder}, nu får du äntligen titta på det i lugn och ro.',
    '{gift} är låst. Ni andra kan sluta titta på det nu.',
  ],
  lastCall: [
    'Alla paket är öppnade. Sista chansen att stjäla, sen är det för sent att ångra sig.',
    'Nu är allt öppnat. Titta er omkring. Är du nöjd, eller ska du ställa till det?',
    'Sista chansen! Den som är nöjd säger till på mobilen. Ni andra vet vad ni ska göra.',
    'Sista chansen att stjäla. Det brukar sluta i kaos, så varför inte i år också.',
    'Allt är öppnat. Nu vet ni vad som finns, och vem som har det.',
  ],
  quickOpens: [
    'Snabbfråga! Alla svarar på mobilen. Ni har tjugo sekunder.',
    'Snabbfråga till alla. Svara på mobilen. Rätt svar ger stilpoäng.',
    'Alla tar fram mobilen. Snabbfråga, tjugo sekunder.',
    'Snabbfråga! Lägg ifrån er pepparkakorna och ta fram mobilen.',
    'Paus i bråket. Snabbfråga till alla, på mobilen.',
    'Snabbfråga! Tjugo sekunder. Den som googlar ser vi.',
  ],
  quickFirst: [
    '{name} var först med rätt svar. Ja, {name}, vi såg.',
    'Rätt och snabbast: {name}. Ni andra satt och tittade på varandra.',
    '{name} tar poängen. Säg inget, {name}. Njut i tysthet.',
    '{name} var snabbast och hade rätt. Det är inte ofta man får båda.',
    '{name} hade svaret innan frågan var färdigläst.',
  ],
  quickNobody: [
    'Ingen hade rätt. Ingen. Vi är släkt allihop, det förklarar en del.',
    'Noll rätt. Det här säger vi inte till någon.',
    'Ingen hade rätt. Bra jobbat, laget.',
    'Ingen hade rätt. Frågan var inte svår. Vi går vidare.',
    'Ingen fick rätt. Vi skyller på frågan.',
  ],
  saidDone: [
    '{name} är klar och stjäl inte mer. Någon i familjen måste vara den vuxna.',
    '{name} stjäl inte mer. Nöjd, eller bara feg? Vi frågar inte.',
    '{name} har lagt ner. Tack, {name}, då vet vi var vi har dig.',
    '{name} stjäl inte mer. Antingen nöjd, eller så är det ett riktigt bra paket. Kolla vad {name} har.',
  ],
  revenge: [
    'Hämnd! {name} tar tillbaka sitt paket. Det här har {name} väntat på.',
    'Hämnd! {name} har sitt paket igen. Ingen glömmer något i den här familjen.',
  ],
  hattrick: [
    'Hattrick! {name} har vunnit tre dueller i rad. Kan någon ta ner {name} på jorden?',
    'Tre raka för {name}. Nu blir det outhärdligt på vägen hem.',
  ],
  ended: [
    'Det var allt! Alla har ett paket, och alla pratar fortfarande med varandra. Tror jag.',
    'Spelet är slut. Inga byten, inga kvitton, inget tjat.',
    'Tack för i kväll. Nu kramas ni, och så säger ingen något mer om vem som stal vad.',
  ],
};

/* What happened, said plainly, before a remark about one of the people in it (see family-lines.example.js). */
const SWEDISH_PLAINLY = {
  stealStarts: '{stealer} vill ha {owner}s paket.',
  stealerWins: '{stealer} tar paketet från {owner}.',
  ownerDefends: '{owner} behåller paketet.',
  quickFirst: '{name} var först med rätt svar.',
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
  trivia: ['trivia', ['Gissa med självförtroende, det brukar funka.', 'Lycka till. Det behöver ni.', 'Allt ni har läst på muggen betalar sig nu.', 'Den som vet säger det. Den som inte vet säger det ännu högre.', 'Ett av svaren är rätt. De andra tre ser också ganska rätt ut.']],
  nintendo: ['Nintendo', ['Här står mycket prestige på spel.', 'Någon har tränat inför det här hela livet.', 'Nu får vi veta vem som faktiskt fick hålla i handkontrollen.', 'Gamla bråk om vems tur det var avgörs nu, en gång för alla.', 'Ingen blåser i kassetten. Det hjälpte aldrig ändå.']],
  makeup_and_series: ['smink och serier', ['Alla timmar framför Netflix lönar sig äntligen.', 'Nu blir det vetenskap på hög nivå.', 'Den som har sett alla säsonger två gånger har ett försprång. Och ett problem.', 'Nu räknas varje ”ett avsnitt till” som träning.', 'Concealer eller cliffhanger. Båda döljer något.']],
  about_us: ['känner du familjen', ['Det här kan bli pinsamt.', 'Nu får vi se vem som faktiskt lyssnar vid middagarna.', 'Allt ni har hört vid julbordet får nu användas som bevis.', 'Den som har lyssnat vinner. Den som har pratat förlorar.', 'Det är farligt att veta för mycket om sina syskon. I kväll ger det poäng.']],
  maths: ['matte', ['Fram med fingrarna.', 'Huvudräkning. Det här kommer att göra ont.', 'Det här är som skolan, fast med glögg och utan lärare.', 'Snabbt eller rätt. Helst båda, men det brukar bli det ena.', 'Ingen miniräknare. Mobilen är till för att svara, inte för att fuska.']],
  guesstimate: ['gissa siffran', ['Ingen vet, men alla låtsas.', 'Gissa friskt!', 'Den som kommer närmast vinner. Den som säger en miljon förlorar med stil.', 'Säg ett tal och se ut som om ni har räknat på det.', 'Det här är ingen kunskap. Det är magkänsla med siffror.']],
  reaction: ['reaktionstest', ['Ställ ifrån er glöggen.', 'Snabbast vinner. Glöggen kan vänta.', 'Vänta på signalen. Den som trycker för tidigt får leva med det.', 'Tummen på skärmen och blicken framåt.', 'Här hjälper inga kunskaper. Bara reflexer och lite tur.']],
  rps: ['sten, sax, påse', ['Ren skicklighet. Ingen tur alls.', 'Strategi på högsta nivå.', 'Så avgjordes vem som fick sitta fram i bilen. Nu avgör det ett paket.', 'Ingen börjar med sten. Utom alla.', 'Psykologi på högsta nivå. Eller slump. Det vet ingen.']],
  fifty_fifty: ['femtio femtio', ['Nu blir det personligt.', 'Ni andra dömer. Helt opartiskt, förstås.', 'Ni känner dem båda. Rösta som om ingen ser er.', 'Ingen kan plugga på det här. Man är som man är.', 'Ni andra röstar. Det här är inte rätt kväll att vara snäll.']],
  stage: ['scenduell', ['Här ryker all värdighet.', 'Fram med mobilerna, det här måste filmas.', 'Publiken röstar. Publiken är er familj. Lycka till.', 'Det finns ingen ribba. Den ligger redan på golvet.', 'Det som händer nu kommer att nämnas varje jul.']],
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
    name: 'Svenska', code: 'sv-SE', lines: SWEDISH, duels: SWEDISH_DUELS, plainly: SWEDISH_PLAINLY,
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
/* The lines of one moment are said in a shuffled round: none is said again until all of them have been, and a new round
   never starts with the line that ended the last one. Kept for as long as the page is open. */
const unsaidOf = new WeakMap();
const lastSaidOf = new WeakMap();
function pickUnsaid(lines){
  let unsaid = unsaidOf.get(lines);
  const roundIsOver = !unsaid || !unsaid.length;
  if (roundIsOver) { unsaid = [...lines]; unsaidOf.set(lines, unsaid); }
  const lastSaid = lastSaidOf.get(lines);
  const notJustSaid = unsaid.filter(line => line !== lastSaid);
  const choices = notJustSaid.length ? notJustSaid : unsaid;
  const line = choices[Math.floor(Math.random() * choices.length)];
  unsaid.splice(unsaid.indexOf(line), 1);
  lastSaidOf.set(lines, line);
  return line;
}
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

/* ---- remarks about the people playing ----
   family-lines.js sets window.FamilyLines = {name: {steals, robbed, wins, loses, quick}}, each a list of remarks,
   and {name: {against: {otherName: [...]}}} for when those two meet, whoever started it.
   A remark follows the plain statement of what happened. About half the moments get one, when there is one to say,
   and none is said twice until all of that kind have been said. */
const SHARE_OF_MOMENTS_MADE_PERSONAL = .5;
const ROLES_IN = {
  stealStarts: words => [[words.stealer, 'steals', words.owner], [words.owner, 'robbed', words.stealer]],
  stealerWins: words => [[words.stealer, 'wins', words.owner], [words.owner, 'loses', words.stealer]],
  ownerDefends: words => [[words.owner, 'wins', words.stealer], [words.stealer, 'loses', words.owner]],
  quickFirst: words => [[words.name, 'quick', '']],
};
const familyLines = document.createElement('script');
familyLines.src = '/static/family-lines.js';   // missing on a fresh checkout: then nobody is teased by name
document.head.appendChild(familyLines);
const saidAbout = new Set();
let lastPersonalRemark = null;
const linesOf = name => (window.FamilyLines || {})[String(name).toLowerCase()] || {};
const remarksAbout = (name, role) => linesOf(name)[role] || [];
const remarksWhenTheyMeet = (name, other) => (linesOf(name).against || {})[String(other).toLowerCase()] || [];
function personalLine(event, words){
  const plainly = spoken().plainly && spoken().plainly[event];
  if (!plainly || !ROLES_IN[event]) return null;
  const aSteal = event === 'stealStarts';
  const possible = ROLES_IN[event](words).flatMap(([me, role, other]) =>
    [...remarksAbout(me, role), ...(aSteal ? remarksWhenTheyMeet(me, other) : [])].map(remark => ({remark, me, other})));
  if (!possible.length) return null;
  let unsaid = possible.filter(({remark}) => !saidAbout.has(remark));
  if (!unsaid.length) {
    possible.forEach(({remark}) => saidAbout.delete(remark));
    const canAvoidTheLastOne = possible.some(({remark}) => remark !== lastPersonalRemark);
    unsaid = canAvoidTheLastOne ? possible.filter(({remark}) => remark !== lastPersonalRemark) : possible;
  }
  const {remark, me, other} = pick(unsaid);
  saidAbout.add(remark);
  lastPersonalRemark = remark;
  return `${fill(plainly, words)} ${fill(remark, {...words, me, other})}`;
}

/* One line at a time, each handed to the browser only when the last has finished. Left to the browser's own queue,
   a line still waiting its turn would count as a voice that never started: sayNow would cut the line being said
   and repeat the waiting one in another voice. */
const LONGEST_LINE_SECONDS = 20;
let lineInProgress = Promise.resolve();
function speak(text, delayMs = 0){
  const isSilent = !canSpeak || switchedOff || !voice;
  if (isSilent || waiting >= MOST_LINES_WAITING) return;
  waiting += 1;
  const done = () => { waiting = Math.max(0, waiting - 1); };
  const sayAfterTheLineBefore = () => new Promise(finished => {
    setTimeout(finished, LONGEST_LINE_SECONDS * 1000);   // a browser that never says a line ended must not silence the evening
    switchedOff ? finished() : sayNow(text, finished);
  });
  setTimeout(() => { lineInProgress = lineInProgress.then(sayAfterTheLineBefore).then(done); }, Math.max(0, delayMs));
}

window.Narrator = {
  /* Safari speaks only if the first line starts inside a click, so the start overlay's click says hello at once */
  wakeUp(){
    if (!canSpeak || switchedOff) return;
    if (voice) return sayNow(pickUnsaid(spoken().lines.soundOn));
    const silentUnlock = new SpeechSynthesisUtterance(' ');   // no good voice yet: unlock speech without a robot saying hello
    silentUnlock.volume = 0;
    speechSynthesis.speak(silentUnlock);
  },
  say(event, words = {}, delayMs = 0){
    const lines = spoken().lines[event];
    const aboutSomeone = Math.random() < SHARE_OF_MOMENTS_MADE_PERSONAL ? personalLine(event, words) : null;
    if (aboutSomeone) speak(aboutSomeone, delayMs);
    else if (lines) speak(fill(pickUnsaid(lines), words), delayMs);
  },
  sayDuel(category, words = {}){
    const known = spoken().duels[category];
    if (known) speak(`${spoken().announce(words.picker, known[0])} ${pickUnsaid(known[1])}`);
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
  test(){ if (canSpeak && voice && !switchedOff) sayNow(pickUnsaid(spoken().lines.soundOn)); },
  /* what the start overlay and the settings say about the voice, in Swedish like the rest of the screen */
  status(){
    if (!canSpeak || !voice) return {on: false, text: `Ingen bra röst på ${spoken().name.toLowerCase()} finns i den här webbläsaren, så berättaren är tyst. Prova Chrome.`};
    return switchedOff ? {on: false, text: `Berättarrösten (${voice.name}) är avstängd. Tryck R för att slå på den.`}
      : {on: true, text: `Berättarrösten (${voice.name}) är på. Tryck R för att stänga av den.`};
  },
  onChange(tell){ listeners.push(tell); },
};
})();
