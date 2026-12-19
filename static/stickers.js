/* The photo editor on the phone: a colour filter and Christmas stickers, before a selfie is sent.

   PhotoEditor.open(file, longestSide) resolves to a JPEG data URL, or to null when the player cancels.
   Everything happens on the phone: the server only ever gets the finished picture.

   Filters are computed pixel by pixel rather than with canvas `filter`, which not every phone browser supports.
   Stickers are dragged with one finger and resized and turned with two. */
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

/* Each filter changes one pixel's r, g and b. */
const FILTERS = [
  {id: 'none', label: 'Ingen'},
  {id: 'warm', label: 'Brasa', pixel: (r, g, b) => [r * 1.12 + 12, g * 1.02 + 4, b * .86]},
  {id: 'mono', label: 'Svartvit', pixel: (r, g, b) => { const y = .3 * r + .59 * g + .11 * b; const c = (y - 128) * 1.15 + 128; return [c, c, c]; }},
  {id: 'retro', label: 'Retro', pixel: (r, g, b) => [(.393 * r + .769 * g + .189 * b) * .92 + 10, (.349 * r + .686 * g + .168 * b) * .92 + 6, (.272 * r + .534 * g + .131 * b) * .92]},
  {id: 'frost', label: 'Frost', pixel: (r, g, b) => [r * .9 + 10, g * .98 + 14, b * 1.12 + 22]},
  {id: 'tinsel', label: 'Glitter', pixel: (r, g, b) => { const y = .3 * r + .59 * g + .11 * b; return [y + (r - y) * 1.6, y + (g - y) * 1.6, y + (b - y) * 1.6].map(v => (v - 128) * 1.12 + 128); }}
];

const clamp = v => v < 0 ? 0 : v > 255 ? 255 : v;
const loadImage = src => new Promise((resolve, reject) => { const img = new Image(); img.onload = () => resolve(img); img.onerror = reject; img.src = src; });
const svgImages = {};
const stickerImage = sticker => svgImages[sticker.id] || (svgImages[sticker.id] = loadImage('data:image/svg+xml;charset=utf-8,' + encodeURIComponent(sticker.svg)));

const CSS = `
.pe{position:fixed;inset:0;z-index:1000;background:#07140d;display:flex;flex-direction:column;color:#fff8ea;font:600 16px system-ui,-apple-system,sans-serif;touch-action:none}
.pe-stage{flex:1;min-height:0;display:flex;align-items:center;justify-content:center;padding:10px}
.pe-stage canvas{max-width:100%;max-height:100%;border-radius:12px;box-shadow:0 0 0 3px #e7b84f,0 10px 40px rgba(0,0,0,.6);touch-action:none}
.pe-tabs{display:flex;gap:8px;padding:0 10px}
.pe-tabs button,.pe-bar button,.pe-tools button{border:0;border-radius:99px;padding:10px 14px;font:700 15px system-ui,sans-serif;background:#163a26;color:#fff8ea}
.pe-tabs button.on{background:#e7b84f;color:#2a1a00}
.pe-strip{display:flex;gap:8px;overflow-x:auto;padding:10px;scrollbar-width:none}
.pe-strip button{flex:none;width:62px;height:62px;border-radius:14px;border:2px solid #24503a;background:#0f2a1c;font-size:34px;display:flex;align-items:center;justify-content:center;padding:4px;color:#fff8ea}
.pe-strip button img{max-width:100%;max-height:100%}
.pe-strip button.on{border-color:#e7b84f}
.pe-strip.filters button{width:auto;font:700 14px system-ui,sans-serif;padding:0 14px}
.pe-tools{display:flex;gap:6px;justify-content:center;padding:0 10px;min-height:42px}
.pe-bar{display:flex;gap:10px;padding:10px 10px calc(12px + env(safe-area-inset-bottom))}
.pe-bar button{flex:1;padding:15px;font-size:17px}
.pe-bar .done{background:#c8102e;color:#fff}
.pe-hint{text-align:center;font-size:13px;color:#b9cdbf;padding:0 10px}`;

function open(file, longestSide){
  return new Promise(async (resolve) => {
    let photo;
    try { photo = await loadImage(URL.createObjectURL(file)); }
    catch (e) { resolve(Promise.reject(new Error('Fotot gick inte att läsa. Försök igen.'))); return; }
    if (!document.getElementById('pe-style')) {
      const style = document.createElement('style'); style.id = 'pe-style'; style.textContent = CSS; document.head.appendChild(style);
    }

    const scale = Math.min(1, longestSide / Math.max(photo.naturalWidth, photo.naturalHeight));
    const width = Math.round(photo.naturalWidth * scale), height = Math.round(photo.naturalHeight * scale);
    const base = document.createElement('canvas'); base.width = width; base.height = height;
    const baseContext = base.getContext('2d');
    baseContext.drawImage(photo, 0, 0, width, height);
    const original = baseContext.getImageData(0, 0, width, height);
    URL.revokeObjectURL(photo.src);

    const root = document.createElement('div');
    root.className = 'pe';
    root.innerHTML = `<div class="pe-stage"><canvas></canvas></div>
      <div class="pe-tabs"><button data-tab="stickers" class="on">Klistermärken</button><button data-tab="filters">Färgfilter</button></div>
      <div class="pe-strip"></div><div class="pe-tools"></div>
      <div class="pe-hint">Dra med ett finger. Nyp med två för att ändra storlek och vrida.</div>
      <div class="pe-bar"><button data-act="cancel">Avbryt</button><button data-act="done" class="done">Klar 🎄</button></div>`;
    document.body.appendChild(root);
    const scrollingBefore = document.body.style.overflow;
    document.body.style.overflow = 'hidden';   // the page behind must not scroll while a finger edits the photo
    const view = root.querySelector('canvas');
    view.width = width; view.height = height;
    const context = view.getContext('2d');

    let tab = 'stickers', filter = 'none', selected = null;
    const placed = [];   // {sticker, image, x, y, size, angle}: position and size in photo pixels

    function applyFilter(){
      const chosen = FILTERS.find(f => f.id === filter);
      if (!chosen.pixel) { baseContext.putImageData(original, 0, 0); return draw(); }
      const out = new ImageData(width, height), from = original.data, to = out.data;
      for (let i = 0; i < from.length; i += 4) {
        const [r, g, b] = chosen.pixel(from[i], from[i + 1], from[i + 2]);
        to[i] = clamp(r); to[i + 1] = clamp(g); to[i + 2] = clamp(b); to[i + 3] = 255;
      }
      baseContext.putImageData(out, 0, 0);
      draw();
    }

    function drawSticker(target, item){
      target.save();
      target.translate(item.x, item.y);
      target.rotate(item.angle);
      if (item.image) {
        const h = item.size * item.image.naturalHeight / item.image.naturalWidth;
        target.drawImage(item.image, -item.size / 2, -h / 2, item.size, h);
      } else {
        target.font = `${item.size}px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif`;
        target.textAlign = 'center'; target.textBaseline = 'middle';
        target.fillText(item.sticker.emoji, 0, 0);
      }
      target.restore();
    }

    function draw(){
      context.drawImage(base, 0, 0);
      placed.forEach(item => drawSticker(context, item));
      if (selected) {
        context.save();
        context.translate(selected.x, selected.y); context.rotate(selected.angle);
        context.strokeStyle = '#e7b84f'; context.lineWidth = Math.max(2, width / 250);
        context.setLineDash([10, 8]);
        const half = selected.size * .6;
        context.strokeRect(-half, -half, half * 2, half * 2);
        context.restore();
      }
    }

    function strip(){
      const holder = root.querySelector('.pe-strip');
      holder.classList.toggle('filters', tab === 'filters');
      holder.innerHTML = tab === 'filters'
        ? FILTERS.map(f => `<button data-filter="${f.id}" class="${f.id === filter ? 'on' : ''}">${f.label}</button>`).join('')
        : STICKERS.map((s, i) => `<button data-sticker="${i}">${s.emoji || `<img src="data:image/svg+xml;charset=utf-8,${encodeURIComponent(s.svg)}" alt="">`}</button>`).join('');
      root.querySelectorAll('.pe-tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === tab));
      tools();
    }
    function tools(){
      root.querySelector('.pe-tools').innerHTML = selected
        ? `<button data-tool="smaller">Mindre</button><button data-tool="bigger">Större</button><button data-tool="turn">Vrid ↻</button><button data-tool="remove">Ta bort</button>`
        : '';
    }

    async function addSticker(sticker){
      const image = sticker.svg ? await stickerImage(sticker) : null;
      const size = Math.min(width, height) * (sticker.width || .2);
      const item = {sticker, image, x: width / 2, y: height / 2.4, size, angle: 0};
      placed.push(item); selected = item; tools(); draw();
    }

    /* touches, in photo pixels */
    const pointers = new Map();
    let gesture = null;
    const toPhoto = e => { const box = view.getBoundingClientRect(); return {x: (e.clientX - box.left) * width / box.width, y: (e.clientY - box.top) * height / box.height}; };
    const hit = point => [...placed].reverse().find(item => Math.hypot(point.x - item.x, point.y - item.y) < item.size * .6);
    const spread = () => { const [a, b] = [...pointers.values()]; return {distance: Math.hypot(a.x - b.x, a.y - b.y), angle: Math.atan2(b.y - a.y, b.x - a.x)}; };

    view.addEventListener('pointerdown', e => {
      view.setPointerCapture(e.pointerId);
      const point = toPhoto(e);
      pointers.set(e.pointerId, point);
      if (pointers.size === 1) {
        selected = hit(point) || null;
        if (selected) { placed.splice(placed.indexOf(selected), 1); placed.push(selected); }
        gesture = selected ? {kind: 'drag', from: point, start: {x: selected.x, y: selected.y}} : null;
      } else if (pointers.size === 2 && selected) {
        gesture = {kind: 'pinch', from: spread(), size: selected.size, angle: selected.angle};
      }
      tools(); draw();
    });
    view.addEventListener('pointermove', e => {
      if (!pointers.has(e.pointerId)) return;
      pointers.set(e.pointerId, toPhoto(e));
      if (!gesture || !selected) return;
      if (gesture.kind === 'drag' && pointers.size === 1) {
        const now = pointers.get(e.pointerId);
        selected.x = gesture.start.x + now.x - gesture.from.x;
        selected.y = gesture.start.y + now.y - gesture.from.y;
      } else if (gesture.kind === 'pinch' && pointers.size === 2) {
        const now = spread();
        selected.size = Math.max(20, gesture.size * now.distance / gesture.from.distance);
        selected.angle = gesture.angle + now.angle - gesture.from.angle;
      }
      draw();
    });
    const letGo = e => { pointers.delete(e.pointerId); if (pointers.size < 2 && gesture && gesture.kind === 'pinch') gesture = null; if (!pointers.size) gesture = null; };
    view.addEventListener('pointerup', letGo);
    view.addEventListener('pointercancel', letGo);

    function finish(result){ document.body.style.overflow = scrollingBefore; root.remove(); resolve(result); }

    root.addEventListener('click', e => {
      const button = e.target.closest('button');
      if (!button) return;
      const d = button.dataset;
      if (d.tab) { tab = d.tab; strip(); }
      if (d.filter) { filter = d.filter; strip(); applyFilter(); }
      if (d.sticker) addSticker(STICKERS[Number(d.sticker)]);
      if (d.tool && selected) {
        if (d.tool === 'bigger') selected.size *= 1.2;
        if (d.tool === 'smaller') selected.size = Math.max(20, selected.size / 1.2);
        if (d.tool === 'turn') selected.angle += Math.PI / 12;
        if (d.tool === 'remove') { placed.splice(placed.indexOf(selected), 1); selected = null; tools(); }
        draw();
      }
      if (d.act === 'cancel') finish(null);
      if (d.act === 'done') {
        const out = document.createElement('canvas'); out.width = width; out.height = height;
        const outContext = out.getContext('2d');
        outContext.drawImage(base, 0, 0);
        placed.forEach(item => drawSticker(outContext, item));
        finish(out.toDataURL('image/jpeg', 0.85));
      }
    });

    strip(); draw();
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
