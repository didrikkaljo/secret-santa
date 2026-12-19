/* Kvällens bild: one picture of how the evening ended, to keep and to send to the family chat.
   It is the last edition's front page: who went home with which gift (face, gift photo, how often it was stolen),
   the style points and the awards. Drawn on a canvas in the browser from the end screen's view; the photos come
   from this server, so the canvas can be saved. Memento.make(view) gives a canvas; the big screen and the phones
   each decide how to hand it over. */
(() => {
const WIDTH = 1080, MARGIN = 60;
const ROW = 178, FACE = 124, PHOTO = 132;
/* Always the day edition, whichever screen makes it, so everyone saves the same picture. The inks are those of
   julbladet.css; a canvas cannot read an edition it is not shown in. */
const PAPER = '#e3d6b9', SHEET = '#f6eedb', INK = '#16130f', RED = '#c5281c', FADED = '#5d5140';
const HEADLINE = (px, weight = 900) => `${weight} extra-condensed ${px}px Archivo, 'Arial Narrow', sans-serif`;
const LABEL = px => `800 ${px}px Archivo, sans-serif`;
const TEXT = (px, style = '') => `${style} ${px}px Newsreader, Georgia, serif`;
const MASTHEAD = px => `${px}px UnifrakturMaguntia, Georgia, serif`;
const SIGN_OFFS = ['Inga vänskaper förstördes. Tror vi.', 'Byten görs inte. Det finns inga kvitton.', 'Vi ses nästa jul. Kanske.', 'Familjen är fortfarande intakt. Typ.'];

const photoUrl = name => name ? '/photos/' + encodeURIComponent(name) : '';
function loadImage(src){
  return new Promise(resolve => {
    if (!src) return resolve(null);
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);   // a missing photo leaves an empty frame, not a broken picture
    img.src = src;
  });
}

/* A photo printed in one ink: cropped to cover its box, then turned grey with more contrast. Done pixel by pixel,
   since a phone's canvas has no filter. */
function printedInOneInk(img, w, h){
  const plate = document.createElement('canvas');
  plate.width = w; plate.height = h;
  const ctx = plate.getContext('2d');
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, w, h);
  if (!img) return plate;
  const scale = Math.max(w / img.naturalWidth, h / img.naturalHeight);
  const sw = w / scale, sh = h / scale;
  ctx.drawImage(img, (img.naturalWidth - sw) / 2, (img.naturalHeight - sh) / 2, sw, sh, 0, 0, w, h);
  const pixels = ctx.getImageData(0, 0, w, h);
  const CONTRAST = 1.4, LIFT = 22;
  for (let i = 0; i < pixels.data.length; i += 4) {
    const grey = .299 * pixels.data[i] + .587 * pixels.data[i + 1] + .114 * pixels.data[i + 2];
    const printed = Math.max(0, Math.min(255, (grey - 128) * CONTRAST + 128 + LIFT));
    pixels.data[i] = pixels.data[i + 1] = pixels.data[i + 2] = printed;
  }
  ctx.putImageData(pixels, 0, 0);
  return plate;
}

/* a face is a round iris shot, a gift's photo a framed square */
function drawFace(ctx, img, x, y, size){
  ctx.save();
  ctx.beginPath(); ctx.arc(x + size / 2, y + size / 2, size / 2, 0, Math.PI * 2); ctx.clip();
  ctx.drawImage(printedInOneInk(img, size, size), x, y);
  ctx.restore();
  ctx.lineWidth = 6; ctx.strokeStyle = INK;
  ctx.beginPath(); ctx.arc(x + size / 2, y + size / 2, size / 2, 0, Math.PI * 2); ctx.stroke();
}
function drawGiftPhoto(ctx, img, x, y, size){
  ctx.drawImage(printedInOneInk(img, size, size), x, y);
  ctx.lineWidth = 6; ctx.strokeStyle = INK; ctx.strokeRect(x, y, size, size);
}

function fitText(ctx, text, maxWidth){
  if (ctx.measureText(text).width <= maxWidth) return text;
  let shortened = text;
  while (shortened.length > 1 && ctx.measureText(shortened + '…').width > maxWidth) shortened = shortened.slice(0, -1);
  return shortened + '…';
}

/* a prize's winners under its title: on one line while the letters stay big, else shared out over two */
function winnersOfAPrize(ctx, names, x, y, maxWidth){
  const fits = (text, px) => { ctx.font = HEADLINE(px); return ctx.measureText(text).width <= maxWidth; };
  for (let px = 52; px >= 40; px -= 2) if (fits(names, px)) return ctx.fillText(names, x, y + 50);
  const parts = names.split(' & ');
  const firstLineCount = Math.ceil(parts.length / 2);
  const lines = [parts.slice(0, firstLineCount).join(' & ') + ' &', parts.slice(firstLineCount).join(' & ')];
  let px = 36;
  while (px > 22 && !lines.every(line => fits(line, px))) px -= 2;
  ctx.font = HEADLINE(px);
  lines.forEach((line, i) => ctx.fillText(fitText(ctx, line, maxWidth), x, y + 34 + i * 32));
}

/* small wide capitals, spaced out */
function label(ctx, text, x, y, px, colour = INK){
  ctx.font = LABEL(px); ctx.fillStyle = colour; ctx.letterSpacing = `${px * .15}px`;
  ctx.fillText(text.toUpperCase(), x, y);
  ctx.letterSpacing = '0px';
}

/* a name on a black plate; gives back the plate's width */
function nameplate(ctx, name, x, y, px, maxWidth){
  ctx.font = HEADLINE(px);
  const shown = fitText(ctx, name.toUpperCase(), maxWidth - px * .4);
  const width = ctx.measureText(shown).width + px * .4;
  ctx.fillStyle = INK; ctx.fillRect(x, y, width, px * 1.02);
  ctx.fillStyle = PAPER; ctx.fillText(shown, x + px * .2, y + px * .86);
  return width;
}

const COUNT_WORDS = ['', '', '', 'tre', 'fyra', 'fem', 'sex', 'sju', 'åtta', 'nio', 'tio', 'elva', 'tolv'];
/* a prize the whole room shares is unreadable as a row of names */
function winnersOf(award, view, nameOf){
  const everyoneSharesIt = view.players.length >= 3 && award.players.length === view.players.length;
  if (everyoneSharesIt) return COUNT_WORDS[view.players.length] ? `Alla ${COUNT_WORDS[view.players.length]}` : 'Alla';
  const leftOut = view.players.filter(p => !award.players.includes(p.id));
  const allButOneShareIt = view.players.length >= 4 && leftOut.length === 1;
  if (allButOneShareIt) return `Alla utom ${leftOut[0].name}`;
  return award.players.map(nameOf).join(' & ');
}

async function make(view){
  try {
    await Promise.all([HEADLINE(96), LABEL(20), TEXT(30), TEXT(30, 'italic'), MASTHEAD(96)].map(font => document.fonts.load(font)));
  } catch (e) {}
  const pointsOf = id => (view.style && view.style.points[id]) || 0;
  const giftOf = p => view.gifts.find(g => g.number === p.gift);
  const people = [...view.players].sort((a, b) => (a.gift ?? 1e9) - (b.gift ?? 1e9));
  const ranked = [...view.players].sort((a, b) => pointsOf(b.id) - pointsOf(a.id));
  const champion = ranked.length && pointsOf(ranked[0].id) > 0 ? ranked[0] : null;
  const awards = view.awards || [];
  const nameOf = id => (view.players.find(p => p.id === id) || {}).name || 'någon';
  const prizes = [...(champion ? [{title: 'Flest stilpoäng', who: `${champion.name} (${pointsOf(champion.id)})`}] : []),
    ...awards.map(award => ({title: award.title, who: winnersOf(award, view, nameOf)}))];

  const HEADER = 420, PRIZES_TOP = 96, PRIZE_LINE = 92, WIRE = 96;
  const prizeRows = Math.max(1, Math.ceil(prizes.length / 2));   // two to a row; with no prizes, one line says so
  const height = HEADER + people.length * ROW + PRIZES_TOP + prizeRows * PRIZE_LINE + 40 + WIRE;
  const canvas = document.createElement('canvas');
  canvas.width = WIDTH; canvas.height = height;
  const ctx = canvas.getContext('2d');
  ctx.textBaseline = 'alphabetic';
  ctx.fillStyle = PAPER; ctx.fillRect(0, 0, WIDTH, height);

  /* the masthead, the dateline, and the last edition's headline with the red plate printed a little off */
  ctx.textAlign = 'center'; ctx.fillStyle = INK; ctx.font = MASTHEAD(112);
  ctx.fillText('Julbladet', WIDTH / 2, 128);
  ctx.fillRect(MARGIN, 156, WIDTH - MARGIN * 2, 9);
  ctx.fillRect(MARGIN, 208, WIDTH - MARGIN * 2, 2);
  const date = new Date().toLocaleDateString('sv-SE', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'});
  ctx.textAlign = 'left'; label(ctx, date, MARGIN, 194, 19);
  ctx.textAlign = 'right'; label(ctx, 'Sista upplagan', WIDTH - MARGIN, 194, 19);
  ctx.textAlign = 'left';
  label(ctx, 'Så slutade kvällen', MARGIN, 252, 20, RED);
  const headline = 'VEM GICK HEM MED VAD';
  let headlineSize = 142;
  ctx.font = HEADLINE(headlineSize);
  while (ctx.measureText(headline).width > WIDTH - MARGIN * 2 && headlineSize > 60) ctx.font = HEADLINE(headlineSize -= 4);
  ctx.fillStyle = RED; ctx.fillText(headline, MARGIN + 6, 381);
  ctx.fillStyle = INK; ctx.fillText(headline, MARGIN, 376);

  const [selfies, giftPhotos] = await Promise.all([
    Promise.all(people.map(p => loadImage(photoUrl(p.selfie)))),
    Promise.all(people.map(p => loadImage(photoUrl(giftOf(p)?.photo)))),
  ]);
  people.forEach((p, i) => {
    const top = HEADER + i * ROW;
    ctx.fillStyle = INK; ctx.fillRect(MARGIN, top - 14, WIDTH - MARGIN * 2, 2);
    const middle = top + (ROW - 28) / 2;
    drawFace(ctx, selfies[i], MARGIN + 4, middle - FACE / 2, FACE);
    const gift = giftOf(p);
    const giftX = WIDTH - MARGIN - PHOTO - 4;
    drawGiftPhoto(ctx, giftPhotos[i], giftX, middle - PHOTO / 2, PHOTO);
    const textX = MARGIN + FACE + 30, textWidth = giftX - textX - 28;
    nameplate(ctx, p.name, textX, middle - 66, 54, textWidth);
    ctx.fillStyle = INK; ctx.font = TEXT(31, '600');
    ctx.fillText(fitText(ctx, gift ? (gift.name || `Paket ${gift.number}`) : 'Inget paket', textWidth), textX, middle + 30);
    const stolen = gift && gift.times_stolen ? `stulet ${gift.times_stolen} ${gift.times_stolen === 1 ? 'gång' : 'gånger'}` : '';
    const points = pointsOf(p.id) ? `${pointsOf(p.id)} stilpoäng` : '';
    ctx.fillStyle = FADED; ctx.font = TEXT(25, 'italic');
    ctx.fillText(fitText(ctx, [stolen, points].filter(Boolean).join(' · '), textWidth), textX, middle + 62);
  });

  /* the awards, two to a row in a framed box that casts a hard shadow */
  const boxTop = HEADER + people.length * ROW + 6, boxHeight = PRIZES_TOP + prizeRows * PRIZE_LINE - 6;
  ctx.fillStyle = INK; ctx.fillRect(MARGIN + 10, boxTop + 10, WIDTH - MARGIN * 2, boxHeight);
  ctx.fillStyle = SHEET; ctx.fillRect(MARGIN, boxTop, WIDTH - MARGIN * 2, boxHeight);
  ctx.lineWidth = 6; ctx.strokeStyle = INK; ctx.strokeRect(MARGIN, boxTop, WIDTH - MARGIN * 2, boxHeight);
  label(ctx, 'Kvällens priser', MARGIN + 26, boxTop + 48, 20, RED);
  const column = (WIDTH - MARGIN * 2 - 52) / 2;
  prizes.forEach((prize, i) => {
    const x = MARGIN + 26 + (i % 2) * column, y = boxTop + PRIZES_TOP - 4 + Math.floor(i / 2) * PRIZE_LINE;
    label(ctx, prize.title, x, y, 15, RED);
    ctx.fillStyle = INK;
    winnersOfAPrize(ctx, prize.who.toUpperCase(), x, y, column - 24);
  });
  if (!prizes.length) { ctx.fillStyle = INK; ctx.font = TEXT(32, 'italic'); ctx.fillText('Inga priser i år. Ni var för snälla.', MARGIN + 26, boxTop + PRIZES_TOP + 34); }

  /* the wire along the bottom, printed the other way round */
  ctx.fillStyle = INK; ctx.fillRect(0, height - WIRE, WIDTH, WIRE);
  ctx.textAlign = 'center'; ctx.fillStyle = PAPER; ctx.font = TEXT(34, 'italic');
  ctx.fillText(SIGN_OFFS[Math.floor(Math.random() * SIGN_OFFS.length)], WIDTH / 2, height - WIRE / 2 + 12);
  return canvas;
}

const fileName = () => `julbladet-${new Date().getFullYear()}.jpg`;
const asBlob = canvas => new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.9));

window.Memento = {make, asBlob, fileName};
})();
