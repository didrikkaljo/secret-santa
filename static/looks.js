/* Looks to try on the big screen. V flips between them, and the choice is kept on this screen;
   ?look=a|b|c in the address picks one directly. The looks themselves are in looks.css. */
(() => {
const LOOKS = {
  a: 'Utseende A · som nu',
  b: 'Utseende B · delad skärm som i ett fightingspel, platt titel',
  c: 'Utseende C · som B, med kransar i stället för girlang',
};
const KEYS = Object.keys(LOOKS);
const STORED = 'santa-look';

const fromTheAddress = new URLSearchParams(location.search).get('look');
let look = KEYS.includes(fromTheAddress) ? fromTheAddress : (KEYS.includes(localStorage.getItem(STORED)) ? localStorage.getItem(STORED) : 'a');

function wearLook(){
  for (const key of KEYS) document.body.classList.toggle(`look-${key}`, key === look);
  hangTheWreaths(look === 'c');
}

/* A wreath of fir needles with berries, small gold baubles, warm lights and a velvet bow on top, drawn once as SVG.
   The ring sits at radius 70 of 200, so a join code of 9vh in a 21vh wreath rests on the greenery. */
function wreathSvg(seed){
  const rng = () => (seed = (seed * 9301 + 49297) % 233280) / 233280;
  const greens = ['#123020', '#1a4228', '#245733', '#30703f', '#43884c', '#5fa463'];
  const onTheRing = (angle, wobble) => {
    const r = 70 + (rng() - .5) * wobble;
    return [100 + Math.cos(angle) * r, 100 + Math.sin(angle) * r];
  };
  const needle = (angle, reach, shade) => {
    const [x, y] = onTheRing(angle, 22);
    const towards = rng() * Math.PI * 2, length = reach * (.5 + rng() * .5);
    const colour = greens[Math.min(greens.length - 1, Math.floor(rng() * 4) + shade)];
    return `<path d="M${x.toFixed(1)} ${y.toFixed(1)}l${(Math.cos(towards) * length).toFixed(1)} ${(Math.sin(towards) * length).toFixed(1)}" stroke="${colour}"/>`;
  };
  const back = [], front = [], trimmings = [], lights = [];
  for (let i = 0; i < 420; i++) back.push(needle(rng() * Math.PI * 2, 24, 0));
  for (let i = 0; i < 300; i++) front.push(needle(rng() * Math.PI * 2, 17, 2));
  for (let i = 0; i < 9; i++) {   // red berries in threes
    const [x, y] = onTheRing(i / 9 * Math.PI * 2 + rng() * .3, 16);
    for (const [dx, dy] of [[0, 0], [5, 3], [-1, 6]]) {
      trimmings.push(`<circle cx="${(x + dx).toFixed(1)}" cy="${(y + dy).toFixed(1)}" r="3.4" fill="#b3122e"/><circle cx="${(x + dx - 1).toFixed(1)}" cy="${(y + dy - 1).toFixed(1)}" r="1.1" fill="#ff8a95" opacity=".7"/>`);
    }
  }
  for (let i = 0; i < 6; i++) {   // small gold baubles
    const [x, y] = onTheRing((i + .5) / 6 * Math.PI * 2 + rng() * .3, 14);
    trimmings.push(`<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="5.2" fill="#c8963e"/><circle cx="${(x - 1.6).toFixed(1)}" cy="${(y - 1.6).toFixed(1)}" r="1.8" fill="#ffe7a8" opacity=".8"/>`);
  }
  for (let i = 0; i < 16; i++) {   // warm lights
    const [x, y] = onTheRing(i / 16 * Math.PI * 2 + rng() * .2, 26);
    lights.push(`<circle class="glow" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.4" fill="#ffe3a0" style="--d:${(1 + rng() * 1.4).toFixed(2)}s;animation-delay:-${(rng() * 2).toFixed(2)}s;filter:drop-shadow(0 0 3px #ffc86e)"/>`);
  }
  const bow = `<g transform="translate(100 34) scale(1.7)">
    <path d="M-3 3L-13 30L-5 26L0 33ZM3 3L13 30L5 26L0 33Z" fill="#8d1326"/>
    <path d="M0 0C-22 -18 -30 8 -6 4Z M0 0C22 -18 30 8 6 4Z" fill="#a3162f" stroke="#6d0c1d" stroke-width="1.5"/><circle r="5" fill="#c8243f"/></g>`;
  return `<svg viewBox="0 0 200 200"><g stroke-width="2.4" stroke-linecap="round">${back.join('')}</g>
    <g stroke-width="2" stroke-linecap="round">${front.join('')}</g>${trimmings.join('')}${lights.join('')}${bow}</svg>`;
}

function hangTheWreaths(hang){
  for (const old of document.querySelectorAll('.wreath')) old.remove();
  if (!hang) return;
  for (const [side, seed] of [['left', 7], ['right', 19]]) {
    const wreath = document.createElement('div');
    wreath.className = `wreath ${side}`;
    wreath.innerHTML = wreathSvg(seed);
    document.body.appendChild(wreath);
  }
}

function toast(text){
  const note = document.createElement('div');
  note.className = 'toast'; note.textContent = text;
  document.body.appendChild(note);
  note.addEventListener('animationend', () => note.remove());
}

document.addEventListener('keydown', e => {
  const typingInAMenu = e.target.tagName === 'SELECT';
  if (typingInAMenu || (e.key !== 'v' && e.key !== 'V')) return;
  look = KEYS[(KEYS.indexOf(look) + 1) % KEYS.length];
  localStorage.setItem(STORED, look);
  wearLook();
  toast(LOOKS[look]);
});

wearLook();
})();
