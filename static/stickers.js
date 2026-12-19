/* The photo editor on the phone, before a selfie is sent: crop it to a square, mirror it, and add Christmas stickers.

   PhotoEditor.open(file, longestSide) resolves to a square JPEG data URL, longestSide wide (or the photo's short side,
   if that is smaller), or to null when the player cancels. Everything happens on the phone: the server only ever gets
   the finished picture.

   The photo lies under a fixed square and always covers it: one finger moves it, two zoom it. A gesture whose first
   finger lands on a sticker moves, resizes and turns that sticker instead. Stickers are kept in the photo's own
   pixels, so they ride along when the photo moves. The game prints every face black and white in a round frame: the
   ring and "Som i tryck" show that here, but the picture is saved in colour and without the ring. */
(() => {
const STICKERS = [
  {id: 'hat', svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 150"><path d="M18 118 C38 48 108 -2 172 38 C150 50 142 80 152 112 Z" fill="#d42a2a"/><path d="M60 70 C90 40 130 30 160 40" stroke="#a51d1d" stroke-width="6" fill="none"/><rect x="6" y="104" width="164" height="36" rx="18" fill="#fff"/><circle cx="174" cy="40" r="19" fill="#fff"/></svg>`, width: .55},
  {id: 'beard', svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><path d="M14 36 C4 120 56 194 100 198 C144 194 196 120 186 36 C166 66 144 58 132 78 C120 96 80 96 68 78 C56 58 34 66 14 36 Z" fill="#fff" stroke="#d9d9d9" stroke-width="4"/><path d="M52 70 C76 50 124 50 148 70 C124 84 76 84 52 70 Z" fill="#fff" stroke="#d9d9d9" stroke-width="3"/></svg>`, width: .5},
  {id: 'antlers', svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 120"><g stroke="#8b5a2b" stroke-width="12" stroke-linecap="round" fill="none"><path d="M95 115 C80 80 60 60 30 40"/><path d="M60 62 C55 40 60 20 70 8"/><path d="M42 48 C30 35 20 30 8 32"/><path d="M145 115 C160 80 180 60 210 40"/><path d="M180 62 C185 40 180 20 170 8"/><path d="M198 48 C210 35 220 30 232 32"/></g></svg>`, width: .6},
  {id: 'nose', svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="44" fill="#e0201f"/><circle cx="36" cy="34" r="12" fill="#ff8a80"/></svg>`, width: .14},
  {id: 'scarf', svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 120"><path d="M10 20 C70 50 150 50 210 20 L210 52 C150 82 70 82 10 52 Z" fill="#1f8f4e"/><path d="M40 30 l0 34 M80 40 l0 34 M120 42 l0 34 M160 38 l0 34" stroke="#fff" stroke-width="8"/><path d="M150 60 L176 118 L148 118 L132 66 Z" fill="#1f8f4e"/></svg>`, width: .55},
  {emoji: '🎄'}, {emoji: '⭐'}, {emoji: '❄️'}, {emoji: '🎁'}, {emoji: '🔔'}, {emoji: '🍪'},
  {emoji: '✨'}, {emoji: '🦌'}, {emoji: '🥸'}, {emoji: '👑'}, {emoji: '😇'}, {emoji: '🧦'}
];

const PRINTED = 'grayscale(1) contrast(1.5) brightness(1.25)';   // as .iris img in julbladet.css
const MAX_ZOOM = 4;
const KEPT_DETAIL = 2;   // the photo is kept at twice the square's side: sharp at the zoom a face needs, small enough for a phone
const SMALLEST_STICKER = .04;   // of the square's side
const HINT_PHOTO = 'Dra och nyp fotot så att ansiktet hamnar i ringen. Tryck på ett märke för att sätta dit det.';
const HINT_STICKER = 'Dra märket dit det ska. Nyp med två fingrar för att ändra storlek och vrida.';

const loadImage = src => new Promise((resolve, reject) => { const img = new Image(); img.onload = () => resolve(img); img.onerror = reject; img.src = src; });
const svgImages = {};
const stickerImage = sticker => svgImages[sticker.id] || (svgImages[sticker.id] = loadImage('data:image/svg+xml;charset=utf-8,' + encodeURIComponent(sticker.svg)));
const between = (low, value, high) => Math.min(high, Math.max(low, value));

const CSS = `
.pe{position:fixed;inset:0;z-index:1000;display:flex;justify-content:center;background:#2b2622;touch-action:manipulation;
  overscroll-behavior:none;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none;-webkit-tap-highlight-color:transparent}
.pe *{box-sizing:border-box;margin:0}
.pe-page{display:flex;flex-direction:column;width:100%;max-width:520px;height:100%;background:var(--paper);color:var(--print);
  font-family:var(--font-text);padding:calc(1.4rem + env(safe-area-inset-top)) 0 calc(1.6rem + env(safe-area-inset-bottom))}
.pe-hint{flex:none;height:4.4rem;padding:0 2.2rem;font-size:1.7rem;line-height:1.24;overflow:hidden}
.pe-stage{flex:1;min-height:0;display:grid;place-items:center;padding:1rem 2.2rem 1.2rem;touch-action:none}
.pe-frame{position:relative;border:var(--stroke) solid var(--print);box-shadow:var(--drop) var(--drop) 0 var(--print);
  background:var(--paper-shade);touch-action:none;cursor:grab}
.pe-frame canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
.pe-frame .pe-marks{z-index:2;pointer-events:none}
.pe-frame.printed::after{content:"";position:absolute;inset:0;z-index:1;pointer-events:none;
  background-image:radial-gradient(#000 26%,transparent 28%);background-size:.4rem .4rem;opacity:.28;mix-blend-mode:multiply}
.pe-key{font-family:var(--font-headline);font-stretch:78%;font-weight:800;color:var(--print);background:var(--sheet);
  border:.3rem solid var(--print);border-radius:0;cursor:pointer;line-height:1.1}
.pe-key:active,.pe-key.on{background:var(--spot-yellow);color:var(--dark)}
.pe-row{flex:none;display:flex;gap:.8rem;padding:.8rem 2.2rem 0}
.pe-row .pe-key{flex:1;min-width:0;padding:.8rem .2rem .6rem;font-size:1.9rem;white-space:nowrap}
/* the photo's keys and the selected sticker's keys share one row, so the photo never moves */
.pe-row.idle{display:none}
.pe-check{display:inline-block;width:1.3rem;height:1.3rem;margin-right:.6rem;border:.25rem solid var(--print);vertical-align:-.05em}
.on>.pe-check{background:var(--print)}
.pe-strip{flex:none;display:flex;gap:.8rem;overflow-x:auto;padding:1rem 2.2rem .4rem;scrollbar-width:none;touch-action:pan-x;
  overscroll-behavior-x:contain}
.pe-strip::-webkit-scrollbar{display:none}
.pe-strip .pe-key{flex:none;width:5.4rem;height:5.4rem;padding:.4rem;display:grid;place-items:center;font-size:3rem;line-height:1}
.pe-strip img{max-width:100%;max-height:100%}
.pe-bar{flex:none;display:flex;gap:1.6rem;padding:1.4rem 3rem .8rem 2.2rem}
.pe-bar .pe-key{flex:none;padding:0 1.6rem;font-size:2.1rem}
.pe-bar .press{flex:1;height:6.2rem}
.pe-bar .press .headline{font-size:4.4rem}`;

function addStyle(){
  if (document.getElementById('pe-style')) return;
  const style = document.createElement('style'); style.id = 'pe-style'; style.textContent = CSS; document.head.appendChild(style);
}

function open(file, longestSide){
  return new Promise(async (resolve) => {
    let photo;
    try { photo = await loadImage(URL.createObjectURL(file)); }
    catch (e) { resolve(Promise.reject(new Error('Fotot gick inte att läsa. Försök igen.'))); return; }
    addStyle();

    /* the square's side, in the finished picture's pixels: every position below is in these */
    const naturalShortSide = Math.min(photo.naturalWidth, photo.naturalHeight);
    const side = Math.round(Math.min(longestSide, naturalShortSide));
    const keptScale = Math.min(1, side * KEPT_DETAIL / naturalShortSide);
    const width = Math.round(photo.naturalWidth * keptScale), height = Math.round(photo.naturalHeight * keptScale);
    const source = document.createElement('canvas'); source.width = width; source.height = height;
    source.getContext('2d').drawImage(photo, 0, 0, width, height);
    URL.revokeObjectURL(photo.src);

    const coverZoom = side / Math.min(width, height);
    const crop = {x: side / 2, y: side / 2, zoom: coverZoom, mirrored: false};   // x, y: where the photo's middle lies
    const placed = [];   // {sticker, image, x, y, size, angle}: position and size in the kept photo's pixels
    let selected = null, printed = true;

    const root = document.createElement('div');
    root.className = 'pe';
    root.innerHTML = `<div class="pe-page">
      <p class="pe-hint deck"></p>
      <div class="pe-stage"><div class="pe-frame printed"><canvas class="pe-picture"></canvas><canvas class="pe-marks"></canvas></div></div>
      <div class="pe-row pe-options"><button class="pe-key" data-option="mirror">Spegelvänd</button><button class="pe-key on" data-option="print"><i class="pe-check"></i>Som i tryck</button></div>
      <div class="pe-row pe-tools idle"><button class="pe-key" data-tool="smaller">Mindre</button><button class="pe-key" data-tool="bigger">Större</button><button class="pe-key" data-tool="turn">Vrid</button><button class="pe-key" data-tool="remove">Ta bort</button></div>
      <div class="pe-strip">${STICKERS.map((s, i) => `<button class="pe-key" data-sticker="${i}">${s.emoji || `<img src="data:image/svg+xml;charset=utf-8,${encodeURIComponent(s.svg)}" alt="">`}</button>`).join('')}</div>
      <div class="pe-bar"><button class="pe-key" data-act="cancel">Avbryt</button><button class="press" data-act="done"><span class="headline">Klar</span></button></div>
    </div>`;
    document.body.appendChild(root);
    const scrollingBefore = document.body.style.overflow;
    document.body.style.overflow = 'hidden';   // the page behind must not scroll while a finger edits the photo
    const stage = root.querySelector('.pe-stage'), frame = root.querySelector('.pe-frame');
    const picture = root.querySelector('.pe-picture'), marks = root.querySelector('.pe-marks');
    const pictureContext = picture.getContext('2d'), marksContext = marks.getContext('2d');

    const rootStyle = getComputedStyle(root);
    const ink = name => rootStyle.getPropertyValue(name).trim();
    const inks = {ink: ink('--print') || '#16130f', sheet: ink('--sheet') || '#f6eedb', yellow: ink('--spot-yellow') || '#f0cd57'};

    const facing = () => crop.mirrored ? -1 : 1;
    const toSquare = point => ({x: crop.x + facing() * (point.x - width / 2) * crop.zoom, y: crop.y + (point.y - height / 2) * crop.zoom});
    const toPhoto = point => ({x: width / 2 + facing() * (point.x - crop.x) / crop.zoom, y: height / 2 + (point.y - crop.y) / crop.zoom});

    function keepPhotoCovering(){
      crop.zoom = between(coverZoom, crop.zoom, coverZoom * MAX_ZOOM);
      const halfWidth = width * crop.zoom / 2, halfHeight = height * crop.zoom / 2;
      crop.x = between(side - halfWidth, crop.x, halfWidth);
      crop.y = between(side - halfHeight, crop.y, halfHeight);
    }

    /* the photo and its stickers, in the square's pixels: on the screen and in the finished picture alike */
    function paintPicture(target){
      target.save();
      target.translate(crop.x, crop.y);
      target.scale(facing() * crop.zoom, crop.zoom);
      target.drawImage(source, -width / 2, -height / 2);
      target.restore();
      placed.forEach(item => paintSticker(target, item));
    }
    function paintSticker(target, item){
      const at = toSquare(item), size = item.size * crop.zoom;
      target.save();
      target.translate(at.x, at.y);
      target.rotate(item.angle);
      if (item.image) {
        const imageHeight = size * item.image.naturalHeight / item.image.naturalWidth;
        target.drawImage(item.image, -size / 2, -imageHeight / 2, size, imageHeight);
      } else {
        target.font = `${size}px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif`;
        target.textAlign = 'center'; target.textBaseline = 'middle';
        target.fillText(item.sticker.emoji, 0, 0);
      }
      target.restore();
    }

    /* the ring and the selection: on the screen only, and never under the print filter */
    function paintMarks(target, cssPixel){
      const {ink, sheet, yellow} = inks;
      target.beginPath();
      target.arc(side / 2, side / 2, side / 2 - 2 * cssPixel, 0, Math.PI * 2);
      target.strokeStyle = ink; target.lineWidth = 3 * cssPixel; target.stroke();
      target.strokeStyle = sheet; target.lineWidth = 1.2 * cssPixel; target.stroke();
      if (!selected) return;
      const at = toSquare(selected), half = selected.size * crop.zoom * .6;
      target.save();
      target.translate(at.x, at.y);
      target.rotate(selected.angle);
      target.strokeStyle = ink; target.lineWidth = 6 * cssPixel; target.strokeRect(-half, -half, half * 2, half * 2);
      target.strokeStyle = yellow; target.lineWidth = 3 * cssPixel; target.strokeRect(-half, -half, half * 2, half * 2);
      target.restore();
    }

    let drawQueued = false;
    function draw(){
      drawQueued = false;
      const pixelsPerUnit = picture.width / side;
      [pictureContext, marksContext].forEach(context => {
        context.setTransform(1, 0, 0, 1, 0, 0);
        context.clearRect(0, 0, picture.width, picture.height);
        context.setTransform(pixelsPerUnit, 0, 0, pixelsPerUnit, 0, 0);
      });
      paintPicture(pictureContext);
      paintMarks(marksContext, side / frame.clientWidth);
    }
    const redraw = () => { if (!drawQueued) { drawQueued = true; requestAnimationFrame(draw); } };

    /* the largest square the stage has room for, its shadow included */
    function fitFrame(){
      const stageStyle = getComputedStyle(stage), frameStyle = getComputedStyle(frame);
      const roomWide = stage.clientWidth - parseFloat(stageStyle.paddingLeft) - parseFloat(stageStyle.paddingRight);
      const roomHigh = stage.clientHeight - parseFloat(stageStyle.paddingTop) - parseFloat(stageStyle.paddingBottom);
      const drop = parseFloat(frameStyle.boxShadow.match(/(-?[\d.]+)px/)?.[1]) || 0;
      const border = parseFloat(frameStyle.borderLeftWidth) || 0;
      const inner = Math.max(40, Math.floor(Math.min(roomWide, roomHigh) - drop - 2 * border));
      frame.style.width = frame.style.height = `${inner + 2 * border}px`;
      picture.width = picture.height = marks.width = marks.height = Math.round(inner * (window.devicePixelRatio || 1));
      draw();
    }
    const resizing = new ResizeObserver(fitFrame);
    resizing.observe(stage);

    function showSelection(){
      root.querySelector('.pe-tools').classList.toggle('idle', !selected);
      root.querySelector('.pe-options').classList.toggle('idle', Boolean(selected));
      root.querySelector('.pe-hint').textContent = selected ? HINT_STICKER : HINT_PHOTO;
      redraw();
    }

    async function addSticker(sticker){
      const image = sticker.svg ? await stickerImage(sticker) : null;
      const spot = toPhoto({x: side / 2, y: side / 2.4});
      const item = {sticker, image, x: spot.x, y: spot.y, size: side * (sticker.width || .2) / crop.zoom, angle: 0};
      placed.push(item); selected = item; showSelection();
    }

    function mirror(){
      crop.mirrored = !crop.mirrored;
      crop.x = side - crop.x;   // the same part of the photo stays in the square, the other way round
      placed.forEach(item => { item.angle = -item.angle; });
      redraw();
    }

    function setPrinted(on){
      printed = on;
      picture.style.filter = printed ? PRINTED : 'none';
      frame.classList.toggle('printed', printed);
      root.querySelector('[data-option="print"]').classList.toggle('on', printed);
    }

    /* fingers, in the square's pixels. The first finger decides what the gesture moves until every finger is lifted */
    const fingers = new Map();
    let gesture = null;   // {item (a sticker, or null for the photo), from: the fingers then, start: the item or the crop then}
    const fingerAt = e => { const box = picture.getBoundingClientRect(); return {x: (e.clientX - box.left) * side / box.width, y: (e.clientY - box.top) * side / box.height}; };
    const stickerUnder = point => [...placed].reverse().find(item => {
      const at = toSquare(item);
      return Math.hypot(point.x - at.x, point.y - at.y) < item.size * crop.zoom * .6;
    });
    function spread(){
      const [a, b] = fingers.values();
      if (!b) return {middle: a, distance: 0, angle: 0, two: false};
      return {middle: {x: (a.x + b.x) / 2, y: (a.y + b.y) / 2}, distance: Math.hypot(a.x - b.x, a.y - b.y), angle: Math.atan2(b.y - a.y, b.x - a.x), two: true};
    }
    /* each time a finger lands or lifts, the gesture starts over from where things are, so nothing jumps */
    function restartGesture(item){
      gesture = {item, from: spread(), start: item ? {at: toSquare(item), size: item.size, angle: item.angle} : {...crop}};
    }

    function moveSticker(item, start, from, now){
      const at = {x: between(0, start.at.x + now.middle.x - from.middle.x, side), y: between(0, start.at.y + now.middle.y - from.middle.y, side)};
      Object.assign(item, toPhoto(at));
      const bothPinching = from.two && now.two;
      if (bothPinching) {
        item.size = Math.max(side * SMALLEST_STICKER / crop.zoom, start.size * now.distance / from.distance);
        item.angle = start.angle + now.angle - from.angle;
      }
    }
    function movePhoto(start, from, now){
      const bothPinching = from.two && now.two;
      crop.zoom = between(coverZoom, bothPinching ? start.zoom * now.distance / from.distance : start.zoom, coverZoom * MAX_ZOOM);
      const growth = crop.zoom / start.zoom;   // the photo point under the fingers' middle stays under it
      crop.x = now.middle.x - (from.middle.x - start.x) * growth;
      crop.y = now.middle.y - (from.middle.y - start.y) * growth;
      keepPhotoCovering();
    }

    frame.addEventListener('pointerdown', e => {
      e.preventDefault();
      frame.setPointerCapture(e.pointerId);
      const point = fingerAt(e);
      const isFirstFinger = fingers.size === 0;
      fingers.set(e.pointerId, point);
      if (isFirstFinger) {
        selected = stickerUnder(point) || null;
        if (selected) { placed.splice(placed.indexOf(selected), 1); placed.push(selected); }
        showSelection();
      }
      restartGesture(gesture && !isFirstFinger ? gesture.item : selected);
    });
    frame.addEventListener('pointermove', e => {
      if (!fingers.has(e.pointerId) || !gesture) return;
      fingers.set(e.pointerId, fingerAt(e));
      const now = spread();
      if (gesture.item) moveSticker(gesture.item, gesture.start, gesture.from, now);
      else movePhoto(gesture.start, gesture.from, now);
      redraw();
    });
    const letGo = e => {
      if (!fingers.delete(e.pointerId)) return;
      if (fingers.size) restartGesture(gesture && gesture.item);
      else gesture = null;
    };
    frame.addEventListener('pointerup', letGo);
    frame.addEventListener('pointercancel', letGo);

    function finished(){
      const out = document.createElement('canvas'); out.width = side; out.height = side;
      paintPicture(out.getContext('2d'));
      return out.toDataURL('image/jpeg', 0.85);
    }
    function finish(result){
      resizing.disconnect();
      document.body.style.overflow = scrollingBefore;
      root.remove();
      resolve(result);
    }

    root.addEventListener('click', e => {
      const button = e.target.closest('button');
      if (!button) return;
      const d = button.dataset;
      if (d.sticker) addSticker(STICKERS[Number(d.sticker)]);
      if (d.option === 'mirror') mirror();
      if (d.option === 'print') setPrinted(!printed);
      if (d.tool && selected) {
        if (d.tool === 'bigger') selected.size *= 1.2;
        if (d.tool === 'smaller') selected.size = Math.max(side * SMALLEST_STICKER / crop.zoom, selected.size / 1.2);
        if (d.tool === 'turn') selected.angle += Math.PI / 12;
        if (d.tool === 'remove') { placed.splice(placed.indexOf(selected), 1); selected = null; }
        showSelection();
      }
      if (d.act === 'cancel') finish(null);
      if (d.act === 'done') finish(finished());
    });

    setPrinted(true);
    showSelection();
    fitFrame();
  });
}


/* For a gift photo: no editor, only made small enough to upload in a second. */
async function shrink(file, longestSide){
  let photo;
  try { photo = await loadImage(URL.createObjectURL(file)); }
  catch (e) { throw new Error('Fotot gick inte att läsa. Försök igen.'); }
  const scale = Math.min(1, longestSide / Math.max(photo.naturalWidth, photo.naturalHeight));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(photo.naturalWidth * scale);
  canvas.height = Math.round(photo.naturalHeight * scale);
  canvas.getContext('2d').drawImage(photo, 0, 0, canvas.width, canvas.height);
  URL.revokeObjectURL(photo.src);
  return canvas.toDataURL('image/jpeg', 0.82);
}

window.PhotoEditor = {open, shrink};
})();
