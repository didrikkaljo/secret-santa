/* Kvällens bild: one picture of how the evening ended, to keep and to send to the family chat.
   Who went home with which gift (selfie, gift photo, how often it was stolen), the style points and the awards.
   Drawn on a canvas in the browser from the end screen's view; the photos come from this server, so the canvas
   can be saved. Memento.make(view) gives a canvas; the big screen and the phones each decide how to hand it over. */
(() => {
const WIDTH = 1080, MARGIN = 56;
const ROW = 176, PHOTO = 132;
/* The house colours and typefaces, from theme.css. The house ones, not a phone's own tint, so every phone saves
   the same picture. */
function houseLook(){
  const style = getComputedStyle(document.documentElement);
  const read = (name, fallback) => style.getPropertyValue(name).trim() || fallback;
  return {
    bg: read('--house-bg', '#140a0e'), panel: read('--house-panel', '#26121a'), line: read('--house-line', '#4a2633'),
    glow: read('--house-glow', '#3a1622'), deep: read('--house-deep', '#0a0507'), muted: read('--house-muted', '#bda8ad'),
    ink: read('--ink', '#ecdfcb'), gold: read('--gold', '#e7b84f'), goldLeaf: read('--gold-leaf', '#d9ae55'),
    paper: read('--paper', '#efe2c6'), paperInk: read('--paper-ink', '#3a1622'),
    title: read('--font-title', 'Georgia, serif'), name: read('--font-name', 'Impact, sans-serif'),
    body: read('--font-body', 'system-ui, sans-serif'), gift: read('--font-gift', 'sans-serif'),
  };
}
let COLOURS = houseLook();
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

/* object-fit: cover, into a rounded box or a circle */
function drawCovered(ctx, img, x, y, w, h, radius){
  ctx.save();
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, radius);
  ctx.fillStyle = COLOURS.line;
  ctx.fill();
  ctx.clip();
  if (img) {
    const scale = Math.max(w / img.naturalWidth, h / img.naturalHeight);
    const sw = w / scale, sh = h / scale;
    ctx.drawImage(img, (img.naturalWidth - sw) / 2, (img.naturalHeight - sh) / 2, sw, sh, x, y, w, h);
  }
  ctx.restore();
}

function fitText(ctx, text, maxWidth){
  if (ctx.measureText(text).width <= maxWidth) return text;
  let shortened = text;
  while (shortened.length > 1 && ctx.measureText(shortened + '…').width > maxWidth) shortened = shortened.slice(0, -1);
  return shortened + '…';
}

/* a thin gold frame around the whole picture */
function goldFrame(ctx, height){
  ctx.save();
  ctx.strokeStyle = COLOURS.gold; ctx.globalAlpha = .55; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.roundRect(22, 22, WIDTH - 44, height - 44, 26); ctx.stroke();
  ctx.restore();
}

async function make(view){
  COLOURS = houseLook();
  const TITLE_FONT = COLOURS.title, NAME_FONT = COLOURS.name, BODY_FONT = COLOURS.body, GIFT_FONT = COLOURS.gift;
  try {
    await Promise.all([`900 96px ${TITLE_FONT}`, `46px ${NAME_FONT}`, `500 30px ${BODY_FONT}`, `600 26px ${GIFT_FONT}`].map(font => document.fonts.load(font)));
  } catch (e) {}
  const pointsOf = id => (view.style && view.style.points[id]) || 0;
  const giftOf = p => view.gifts.find(g => g.number === p.gift);
  const people = [...view.players].sort((a, b) => (a.gift ?? 1e9) - (b.gift ?? 1e9));
  const ranked = [...view.players].sort((a, b) => pointsOf(b.id) - pointsOf(a.id));
  const champion = ranked.length && pointsOf(ranked[0].id) > 0 ? ranked[0] : null;
  const awards = view.awards || [];
  const nameOf = id => (view.players.find(p => p.id === id) || {}).name || 'någon';

  const HEADER = 250, PRIZES_TOP = 70, PRIZE_LINE = 64, FOOTER = 130;
  const prizeLines = (champion ? 1 : 0) + awards.length || 1;   // with no prizes, one line says so
  const height = HEADER + people.length * ROW + 40 + PRIZES_TOP + prizeLines * PRIZE_LINE + FOOTER;
  const canvas = document.createElement('canvas');
  canvas.width = WIDTH; canvas.height = height;
  const ctx = canvas.getContext('2d');

  const background = ctx.createRadialGradient(WIDTH / 2, 0, 50, WIDTH / 2, 0, height);
  background.addColorStop(0, COLOURS.glow); background.addColorStop(.6, COLOURS.bg); background.addColorStop(1, COLOURS.deep);
  ctx.fillStyle = background; ctx.fillRect(0, 0, WIDTH, height);
  goldFrame(ctx, height);

  ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
  ctx.fillStyle = COLOURS.goldLeaf; ctx.font = `900 84px ${TITLE_FONT}`;
  ctx.fillText('Secret Santa', WIDTH / 2, 140);
  const date = new Date().toLocaleDateString('sv-SE', {day: 'numeric', month: 'long', year: 'numeric'});
  ctx.fillStyle = COLOURS.muted; ctx.font = `500 32px ${BODY_FONT}`;
  ctx.fillText(`Förjul · ${date} · vem gick hem med vad`, WIDTH / 2, 200);

  const [selfies, giftPhotos] = await Promise.all([
    Promise.all(people.map(p => loadImage(photoUrl(p.selfie)))),
    Promise.all(people.map(p => loadImage(photoUrl(giftOf(p)?.photo)))),
  ]);
  people.forEach((p, i) => {
    const top = HEADER + i * ROW;
    ctx.fillStyle = COLOURS.panel;
    ctx.beginPath(); ctx.roundRect(MARGIN, top, WIDTH - MARGIN * 2, ROW - 20, 28); ctx.fill();
    const middle = top + (ROW - 20) / 2;
    drawCovered(ctx, selfies[i], MARGIN + 18, middle - 60, 120, 120, 60);
    const gift = giftOf(p);
    const giftX = WIDTH - MARGIN - 18 - PHOTO;
    drawCovered(ctx, giftPhotos[i], giftX, middle - PHOTO / 2, PHOTO, PHOTO, 18);
    ctx.textAlign = 'left';
    const textX = MARGIN + 160, textWidth = giftX - textX - 24;
    ctx.fillStyle = COLOURS.ink; ctx.font = `42px ${NAME_FONT}`;
    ctx.fillText(fitText(ctx, p.name, textWidth), textX, middle - 8);
    const stolen = gift && gift.times_stolen ? ` · stulet ${gift.times_stolen}×` : '';
    const points = pointsOf(p.id) ? ` · ⭐ ${pointsOf(p.id)}` : '';
    ctx.fillStyle = COLOURS.gold; ctx.font = `600 24px ${GIFT_FONT}`; ctx.letterSpacing = '4px';
    const giftLabel = gift ? (gift.name || `Paket ${gift.number}`).toUpperCase() : 'INGET PAKET';
    ctx.fillText(fitText(ctx, giftLabel, textWidth), textX, middle + 34);
    ctx.letterSpacing = '0px';
    ctx.fillStyle = COLOURS.muted; ctx.font = `500 24px ${BODY_FONT}`;
    ctx.fillText(fitText(ctx, (stolen + points).replace(/^ · /, ''), textWidth), textX, middle + 66);
  });

  let y = HEADER + people.length * ROW + 40;
  ctx.textAlign = 'left';
  ctx.fillStyle = COLOURS.goldLeaf; ctx.font = `900 48px ${TITLE_FONT}`;
  ctx.fillText('Kvällens priser', MARGIN, y + 44);
  y += PRIZES_TOP;
  const prizeLine = (icon, title, who) => {
    ctx.font = `44px ${BODY_FONT}`; ctx.fillStyle = COLOURS.ink;
    ctx.fillText(icon, MARGIN, y + 44);
    ctx.font = `700 32px ${BODY_FONT}`; ctx.fillStyle = COLOURS.gold;
    ctx.fillText(title, MARGIN + 70, y + 40);
    const titleWidth = ctx.measureText(title + '  ').width;
    ctx.font = `32px ${NAME_FONT}`; ctx.fillStyle = COLOURS.ink;
    ctx.fillText(fitText(ctx, who, WIDTH - MARGIN * 2 - 70 - titleWidth), MARGIN + 70 + titleWidth, y + 40);
    y += PRIZE_LINE;
  };
  if (champion) prizeLine('👑', 'Flest stilpoäng', `${champion.name} (${pointsOf(champion.id)})`);
  awards.forEach(award => prizeLine(award.icon, award.title, award.players.map(nameOf).join(' & ')));
  if (!champion && !awards.length) { ctx.fillStyle = COLOURS.muted; ctx.font = `500 32px ${BODY_FONT}`; ctx.fillText('Inga priser i år. Ni var för snälla.', MARGIN, y + 36); }

  ctx.textAlign = 'center';
  ctx.fillStyle = COLOURS.muted; ctx.font = `italic 500 30px ${BODY_FONT}`;
  ctx.fillText(SIGN_OFFS[Math.floor(Math.random() * SIGN_OFFS.length)], WIDTH / 2, height - 60);
  return canvas;
}

const fileName = () => `forjul-${new Date().getFullYear()}.jpg`;
const asBlob = canvas => new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.9));

window.Memento = {make, asBlob, fileName};
})();
