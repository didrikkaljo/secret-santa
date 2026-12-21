/* The six "challenger approaches" takeovers, played on the big screen when a steal starts.
   - play() takes the names and, optionally, stealerPhoto, victimPhoto and giftPhoto (image URLs);
   - Challenger.unlock() and Challenger.fx expose the synthesized sound to the big-screen page.

   await Challenger.play('versus', {stealer, victim, gift, stealerPhoto, victimPhoto, giftPhoto});
   await Challenger.power({player, playerPhoto, title, effect, detail});   a used superpower: one moment for all seven
   The lengths returned by each animation are mirrored in game/rules.py (TAKEOVER_SECONDS):
   the server waits that long before a duel may start. Change both together. */
(() => {
/* ---------------- audio: all synthesized ---------------- */
const A = {
  ctx:null, master:null, on:true, nb:null,
  init(){
    if(!this.ctx){
      const C = window.AudioContext || window.webkitAudioContext; if(!C) return;
      try{
        this.ctx = new C();
        const comp = this.ctx.createDynamicsCompressor();
        this.master = this.ctx.createGain(); this.master.gain.value = .85;
        this.master.connect(comp); comp.connect(this.ctx.destination);
      }catch(e){ this.ctx = null; return; }
    }
    if(this.ctx.state === 'suspended') this.ctx.resume().catch(()=>{});
  },
  ok(){ return this.on && this.ctx && this.master; },
  t(o){ return this.ctx.currentTime + .03 + o; },
  noise(){
    if(!this.nb){
      const len = this.ctx.sampleRate*2, b = this.ctx.createBuffer(1,len,this.ctx.sampleRate), d = b.getChannelData(0);
      for(let i=0;i<len;i++) d[i] = Math.random()*2-1;
      this.nb = b;
    }
    const s = this.ctx.createBufferSource(); s.buffer = this.nb; return s;
  },
  gain(t, a, peak, dec){
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(.0001,t);
    g.gain.exponentialRampToValueAtTime(peak,t+a);
    g.gain.exponentialRampToValueAtTime(.0001,t+a+dec);
    return g;
  },
  filt(type, f, q=1){ const x = this.ctx.createBiquadFilter(); x.type=type; x.frequency.value=f; x.Q.value=q; return x; },
  whoosh(o=0, dur=.5){
    if(!this.ok()) return; const t = this.t(o);
    const n = this.noise(), f = this.filt('bandpass',300,1.3);
    f.frequency.setValueAtTime(250,t); f.frequency.exponentialRampToValueAtTime(5000,t+dur);
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(.0001,t); g.gain.exponentialRampToValueAtTime(.55,t+dur*.75); g.gain.exponentialRampToValueAtTime(.0001,t+dur);
    n.connect(f).connect(g).connect(this.master); n.start(t); n.stop(t+dur+.05);
  },
  impact(o=0, p=1){
    if(!this.ok()) return; const t = this.t(o);
    const osc = this.ctx.createOscillator(); osc.type='sine';
    osc.frequency.setValueAtTime(160,t); osc.frequency.exponentialRampToValueAtTime(32,t+.55);
    const g = this.gain(t,.005,Math.min(1,.9*p),.8);
    osc.connect(g).connect(this.master); osc.start(t); osc.stop(t+.9);
    const n = this.noise(), f = this.filt('lowpass',1600), g2 = this.gain(t,.003,.7*p,.28);
    n.connect(f).connect(g2).connect(this.master); n.start(t); n.stop(t+.35);
  },
  glass(o=0){
    if(!this.ok()) return; const t = this.t(o);
    const n = this.noise(), f = this.filt('highpass',3500), g = this.gain(t,.002,.45,.55);
    n.connect(f).connect(g).connect(this.master); n.start(t); n.stop(t+.6);
    for(let i=0;i<10;i++){
      const tt = t + Math.random()*.45, osc = this.ctx.createOscillator();
      osc.type='sine'; osc.frequency.value = 2500 + Math.random()*5000;
      const gg = this.gain(tt,.002,.07,.12+Math.random()*.15);
      osc.connect(gg).connect(this.master); osc.start(tt); osc.stop(tt+.35);
    }
  },
  sting(o=0, root=110){
    if(!this.ok()) return; const t = this.t(o);
    const f = this.filt('lowpass',700,4);
    f.frequency.setValueAtTime(600,t); f.frequency.exponentialRampToValueAtTime(3400,t+.12); f.frequency.exponentialRampToValueAtTime(900,t+1.4);
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(.0001,t); g.gain.exponentialRampToValueAtTime(.2,t+.02);
    g.gain.setValueAtTime(.2,t+.5); g.gain.exponentialRampToValueAtTime(.0001,t+1.7);
    f.connect(g).connect(this.master);
    [1,1.5,2,3].forEach(m => [-8,8].forEach(det => {
      const osc = this.ctx.createOscillator(); osc.type='sawtooth';
      osc.frequency.value = root*m; osc.detune.value = det;
      osc.connect(f); osc.start(t); osc.stop(t+1.8);
    }));
  },
  siren(o=0, dur=3){
    if(!this.ok()) return; const t = this.t(o);
    const osc = this.ctx.createOscillator(); osc.type='sawtooth'; osc.frequency.value = 760;
    const lfo = this.ctx.createOscillator(); lfo.frequency.value = 2.2;
    const lg = this.ctx.createGain(); lg.gain.value = 260; lfo.connect(lg).connect(osc.frequency);
    const f = this.filt('lowpass',2400), g = this.ctx.createGain();
    g.gain.setValueAtTime(.0001,t); g.gain.exponentialRampToValueAtTime(.11,t+.08);
    g.gain.setValueAtTime(.11,t+dur-.4); g.gain.exponentialRampToValueAtTime(.0001,t+dur);
    osc.connect(f).connect(g).connect(this.master);
    osc.start(t); lfo.start(t); osc.stop(t+dur+.05); lfo.stop(t+dur+.05);
  },
  roll(o=0, dur=2.2){
    if(!this.ok()) return; const t0 = this.t(o), N = 38;
    for(let i=0;i<N;i++){
      const t = t0 + dur*Math.sqrt(i/N);
      const n = this.noise(), f = this.filt('bandpass',1700,.8), g = this.gain(t,.002,.12+.4*i/N,.07);
      n.connect(f).connect(g).connect(this.master); n.start(t, Math.random()); n.stop(t+.1);
    }
  },
  glitch(o=0, dur=.8){
    if(!this.ok()) return; const t0 = this.t(o), k = Math.floor(dur*22);
    for(let i=0;i<k;i++){
      const t = t0 + Math.random()*dur, osc = this.ctx.createOscillator();
      osc.type='square'; osc.frequency.value = 60 + Math.random()*2200;
      const g = this.gain(t,.002,.06,.03+Math.random()*.05);
      osc.connect(g).connect(this.master); osc.start(t); osc.stop(t+.12);
    }
    const n = this.noise(), f = this.filt('bandpass',3000,.5), g = this.ctx.createGain();
    g.gain.setValueAtTime(.12,t0); g.gain.setValueAtTime(.0001,t0+dur);
    n.connect(f).connect(g).connect(this.master); n.start(t0); n.stop(t0+dur+.02);
  },
  riser(o=0, dur=1.2){
    if(!this.ok()) return; const t = this.t(o);
    const osc = this.ctx.createOscillator(); osc.type='sawtooth';
    osc.frequency.setValueAtTime(70,t); osc.frequency.exponentialRampToValueAtTime(1500,t+dur);
    const f = this.filt('lowpass',400,3); f.frequency.setValueAtTime(300,t); f.frequency.exponentialRampToValueAtTime(7000,t+dur);
    const g = this.ctx.createGain(); g.gain.setValueAtTime(.0001,t); g.gain.exponentialRampToValueAtTime(.22,t+dur); g.gain.setValueAtTime(.0001,t+dur+.02);
    osc.connect(f).connect(g).connect(this.master); osc.start(t); osc.stop(t+dur+.05);
    this.whoosh(o, dur);
  }
};

/* ---------------- helpers ---------------- */
let stage = null;
function theStage(){
  if(!stage){
    stage = document.getElementById('stage');
    if(!stage){ stage = document.createElement('div'); stage.id = 'stage'; document.body.appendChild(stage); }
    stage.addEventListener('click', stop);
  }
  return stage;
}
let current = null;
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function el(tag, cls, parent, html){
  const e = document.createElement(tag);
  if(cls) e.className = cls;
  if(html != null) e.innerHTML = html;
  (parent || theStage()).appendChild(e);
  return e;
}
function size(s, maxVw=16, k=120, maxVh=30){
  const len = Math.max(String(s).length, 4);
  return `min(${maxVw}vw, ${(k/len).toFixed(2)}vw, ${maxVh}vh)`;
}
function shake(node){ node.classList.remove('shake'); void node.offsetWidth; node.classList.add('shake'); }
function flash(parent){ const f = el('div','flash',parent); setTimeout(()=>f.remove(),450); }
function go(node, anim){ if(node) node.style.animation = anim; }
/* photos: a large round portrait of the stealer, and small inline chips in the line under the name */
const portrait = (url, extra='') => url ? `<img class="portrait ${extra}" src="${esc(url)}" alt="">` : '';
const chip = (url, extra='') => url ? `<img class="chip ${extra}" src="${esc(url)}" alt="">` : '';
/* with a portrait above it, the name gets less of the screen's height */
const nameHeight = d => d.stealerPhoto ? 20 : 30;
function subline(d){
  const v = d.victim && `${chip(d.victimPhoto)}<b>${esc(d.victim)}</b>`, g = d.gift && `${chip(d.giftPhoto,'gift')}<b>${esc(d.gift)}</b>`;
  if(v && g) return `vill ta ${g} från ${v}`;
  const theirs = /[sxz]$/i.test(d.victim || '') ? '' : 's';   // Swedish genitive: Linus paket, Nikos paket
  if(v) return `vill ta ${v}${theirs} paket`;
  if(g) return `vill ha ${g}`;
  return 'vill ha DITT paket';
}
function confetti(parent, n=70){
  const colors = ['#f0cd57','#c5281c','#f6eedb','#2c6460'];   // the paper's inks
  for(let i=0;i<n;i++){
    const c = el('div','cf',parent);
    c.style.background = colors[i % colors.length];
    const a = Math.random()*Math.PI*2, r = 25 + Math.random()*55;
    const dx = Math.cos(a)*r, dy = Math.sin(a)*r;
    c.animate([
      {transform:'translate(-50%,-50%) rotate(0)', opacity:1},
      {transform:`translate(calc(-50% + ${dx}vmax), calc(-50% + ${dy}vmax)) rotate(${Math.random()*720-360}deg)`, opacity:1, offset:.6},
      {transform:`translate(calc(-50% + ${dx*1.1}vmax), calc(-50% + ${dy*1.1+25}vmax)) rotate(${Math.random()*1080}deg)`, opacity:0}
    ], {duration:1700+Math.random()*900, easing:'cubic-bezier(.15,.7,.3,1)', fill:'forwards'});
  }
}

/* ---------------- animations ---------------- */
const ANIMS = {

  shatter(d, at){
    const w = el('div','world');
    const bg = el('div','sh-bg',w);
    const cx = 50, cy = 46;
    let svg = '';
    for(let i=0;i<17;i++){
      const ang = i/17*Math.PI*2 + (Math.random()-.5)*.3;
      const len = 45 + Math.random()*45, pts = [`${cx},${cy}`];
      for(let s=1;s<=6;s++){
        const r = len*s/6, a = ang + (Math.random()-.5)*.22;
        pts.push(`${(cx+Math.cos(a)*r).toFixed(1)},${(cy+Math.sin(a)*r).toFixed(1)}`);
      }
      svg += `<polyline pathLength="1" points="${pts.join(' ')}"/>`;
    }
    for(let k=1;k<=3;k++){
      const R = k*6.5 + Math.random()*2, pts = [];
      for(let j=0;j<17;j++){ const a = j/17*Math.PI*2, r = R*(.8+Math.random()*.4); pts.push(`${(cx+Math.cos(a)*r).toFixed(1)},${(cy+Math.sin(a)*r).toFixed(1)}`); }
      svg += `<polygon pathLength="1" points="${pts.join(' ')}"/>`;
    }
    const cracks = el('div','cracks',w,`<svg viewBox="0 0 100 100" preserveAspectRatio="xMidYMid slice">${svg}</svg>`);
    const shards = [];
    for(let i=0;i<30;i++){
      const s = el('div','shard',w);
      const sz = 5 + Math.random()*12, a = Math.random()*Math.PI*2, r = Math.random()*38;
      s.style.width = s.style.height = sz+'vw';
      s.style.left = `calc(${cx + Math.cos(a)*r}% - ${sz/2}vw)`;
      s.style.top  = `calc(${cy + Math.sin(a)*r*1.4}% - ${sz/2}vw)`;
      const p = () => `${(Math.random()*100).toFixed(0)}% ${(Math.random()*100).toFixed(0)}%`;
      s.style.clipPath = `polygon(${p()}, ${p()}, ${p()}${Math.random()>.5?', '+p():''})`;
      s.style.opacity = 0;
      shards.push([s,a]);
    }
    flash(w);
    A.impact(0,1); A.glass(0);
    at(60, () => shards.forEach(([s]) => s.style.opacity = .9));
    at(480, () => {
      cracks.animate([{opacity:1},{opacity:0}], {duration:500, fill:'forwards'});
      go(bg,'fadeIn .4s forwards');
      A.whoosh(0,.4);
      shards.forEach(([s,a]) => {
        const dist = 40 + Math.random()*60;
        s.animate([
          {transform:'none', opacity:.9},
          {transform:`translate(${Math.cos(a)*dist}vw, ${Math.sin(a)*dist + 30}vh) rotate(${Math.random()*900-450}deg) scale(${.4+Math.random()*.6})`, opacity:0}
        ], {duration:1100+Math.random()*700, easing:'cubic-bezier(.2,.6,.35,1)', fill:'forwards'});
      });
    });
    const c = el('div','center',w,
      `<div class="kicker">En utmanare närmar sig</div>
       ${portrait(d.stealerPhoto)}
       <div class="name hot" style="font-size:${size(d.stealer,16,120,nameHeight(d))}">${esc(d.stealer)}</div>
       <div class="sub">${subline(d)}</div>`);
    const k = c.querySelector('.kicker'), face = c.querySelector('.portrait'), n = c.querySelector('.name'), sub = c.querySelector('.sub');
    at(560, () => go(k,'slam .45s cubic-bezier(.2,.8,.2,1) forwards'));
    at(680, () => go(face,'slam .5s cubic-bezier(.2,.8,.2,1) forwards'));
    at(800, () => { go(n,'slam .5s cubic-bezier(.2,.8,.2,1) forwards'); A.impact(.06,.9); A.sting(.06); });
    at(1060, () => shake(w));
    at(1250, () => go(sub,'rise .5s ease-out forwards'));
    /* the pulse replaces the slam, and with it the slam's final opacity: pin the name visible first
       (in the artifact the name vanished here, 1.9 seconds in) */
    at(1900, () => { n.style.opacity = 1; go(n,'pulse 1.2s ease-in-out infinite'); });
    return 4400;
  },

  versus(d, at){
    const w = el('div','world');
    el('div','vs-side vs-l',w,
      `<div class="vs-inner"><div class="vs-role">UTMANARE</div>${portrait(d.stealerPhoto,'big')}<div class="name" style="font-size:${size(d.stealer,11,70,d.stealerPhoto?18:26)}">${esc(d.stealer)}</div></div>`);
    const v = d.victim || '???';
    el('div','vs-side vs-r',w,
      `<div class="vs-inner"><div class="vs-role">FÖRSVARARE</div>${portrait(d.victimPhoto,'big')}<div class="name" style="font-size:${size(v,11,70,d.victimPhoto?18:26)}">${esc(v)}</div></div>`);
    const seam = el('div','vs-seam',w);
    const vs = el('div','vs-mark',w,'VS');
    const banner = el('div','vs-banner',w, d.gift ? `Insats: ${chip(d.giftPhoto,'gift')}<b>${esc(d.gift)}</b>` : 'Ett paket står på spel');
    A.whoosh(0,.4); A.whoosh(.18,.4);
    at(650, () => { seam.animate([{opacity:1},{opacity:0}], {duration:600, fill:'forwards'}); });
    at(720, () => { go(vs,'vsSlam .45s cubic-bezier(.2,.8,.2,1) forwards'); flash(w); shake(w); A.impact(0,1.2); A.sting(0,98); });
    at(1350, () => go(banner,'bannerUp .45s cubic-bezier(.2,.9,.3,1.2) forwards'));
    at(1800, () => w.querySelectorAll('.vs-inner').forEach(x => x.animate(
      [{transform:'translateY(-50%) scale(1)'},{transform:'translateY(-50%) scale(1.06)'}], {duration:2600, fill:'forwards', easing:'ease-out'})));
    return 4600;
  },

  alert(d, at){
    const w = el('div','world al');
    el('div','al-beacon',w); el('div','al-vig',w);
    const rep = (t) => Array(14).fill(t).join(' &nbsp;•&nbsp; ');
    el('div','tape t1',w,`<div class="tape-track">${rep('STÖLDLARM')}</div>`);
    el('div','tape t2',w,`<div class="tape-track">${rep('PAKET I FARA')}</div>`);
    /* the stealer's face takes the place of the warning triangle when there is one */
    const warning = `<svg class="al-icon" viewBox="0 0 100 90"><path d="M50 4 L96 86 H4 Z" fill="#ffd400" stroke="#111" stroke-width="5" stroke-linejoin="round"/><rect x="45" y="30" width="10" height="32" rx="3" fill="#111"/><circle cx="50" cy="73" r="6" fill="#111"/></svg>`;
    const c = el('div','center',w,
      `${d.stealerPhoto ? portrait(d.stealerPhoto) : warning}
       <div class="al-title">Stöld pågår</div>
       <div class="name" style="font-size:${size(d.stealer,14,110,d.stealerPhoto?18:26)}">${esc(d.stealer)}</div>
       <div class="sub">${subline(d)}</div>`);
    const icon = c.querySelector('.portrait, .al-icon'), title = c.querySelector('.al-title'), n = c.querySelector('.name'), sub = c.querySelector('.sub');
    A.siren(0,3.4); A.impact(.25,1);
    at(250, () => { go(icon,'slam .4s forwards'); shake(w); });
    at(500, () => title.classList.add('blink'));
    at(900, () => { go(n,'slam .5s cubic-bezier(.2,.8,.2,1) forwards'); A.impact(0,.8); A.sting(0,123); });
    at(1300, () => go(sub,'rise .5s ease-out forwards'));
    return 4600;
  },

  spotlight(d, at, run){
    const w = el('div','world');
    const content = el('div','sp-content',w);
    for(let i=0;i<12;i++){
      const q = el('div','sp-q',content,'?');
      q.style.left = (8 + Math.random()*84)+'%'; q.style.top = (12 + Math.random()*76)+'%';
      q.style.transform += ` rotate(${Math.random()*40-20}deg)`;
    }
    el('div','center',content,
      `${portrait(d.stealerPhoto)}
       <div class="name" style="font-size:${size(d.stealer,15,110,d.stealerPhoto?18:26)}">${esc(d.stealer)}</div>
       <div class="sub">${subline(d)}</div>`);
    const dark = el('div','sp-dark',w);
    const top = el('div','sp-top',w,'<div class="kicker">Vem vågar…?</div>');
    const pts = [[18,28],[80,30],[26,72],[76,68],[38,40],[50,50]];
    const start = performance.now(), WANDER = 2300;
    const ease = u => u*u*(3-2*u);
    (function f(now){
      if(!run.alive) return;
      const t = Math.max(0, performance.now() - start); let x, y, r;
      if(t < WANDER){
        const seg = t/WANDER*(pts.length-1), i = Math.max(0, Math.min(pts.length-2, Math.floor(seg))), u = ease(seg-i);
        x = pts[i][0] + (pts[i+1][0]-pts[i][0])*u; y = pts[i][1] + (pts[i+1][1]-pts[i][1])*u; r = 11;
      } else {
        x = 50; y = 50;
        const t2 = t - WANDER;
        r = t2 < 250 ? 11 + 13*ease(t2/250) : t2 < 900 ? 24 : 24 + 130*ease(Math.min(1,(t2-900)/700));
      }
      dark.style.background = `radial-gradient(circle at ${x}% ${y}%, rgba(255,240,200,.06) 0, rgba(255,240,200,.02) ${r}vmax, rgba(0,0,0,.97) ${r+4}vmax)`;
      if(t < 5200) requestAnimationFrame(f);
    })(start);
    A.roll(0,2.3);
    at(WANDER, () => {
      const k = top.firstElementChild;
      k.textContent = 'En utmanare närmar sig';
      k.classList.add('hot');
      go(k,'slam .45s cubic-bezier(.2,.8,.2,1) forwards');
      shake(w); A.impact(0,1.2); A.sting(0,104);
    });
    at(WANDER+900, () => { confetti(w, 80); A.whoosh(0,.5); });
    return 5300;
  },

  glitch(d, at, run){
    const w = el('div','world gl');
    const cv = el('canvas','gl-static',w); cv.width = 192; cv.height = 108;
    const cx = cv.getContext('2d'), img = cx.createImageData(192,108);
    const bars = el('div','gl-bars',w);
    const nosig = el('div','gl-nosig',w,'INGEN SIGNAL');
    el('div','gl-roll',w); el('div','gl-scan',w);
    const start = performance.now();
    (function f(now){
      if(!run.alive) return;
      const t = Math.max(0, performance.now() - start), D = img.data;
      for(let i=0;i<D.length;i+=4){ const v = Math.random()*255|0; D[i]=D[i+1]=D[i+2]=v; D[i+3]=255; }
      cx.putImageData(img,0,0);
      cv.style.opacity = t < 950 ? 1 : Math.max(.07, 1-(t-950)/350);
      if(t < 4600) requestAnimationFrame(f);
    })(start);
    A.glitch(0,.95);
    at(700, () => { bars.style.opacity = 1; nosig.style.display = 'none'; });
    at(830, () => { bars.style.opacity = 0; });
    const c = el('div','center',w,
      `<div class="mono">&gt; INKOMMANDE SÄNDNING_</div>
       ${portrait(d.stealerPhoto)}
       <div class="name glitch" data-text="${esc(d.stealer)}" style="font-size:${size(d.stealer,15,110,d.stealerPhoto?16:26)}">${esc(d.stealer)}</div>
       <div class="mono typed" style="color:#fff"></div>
       <div class="sub">${subline(d)}</div>`);
    const m1 = c.querySelector('.mono'), face = c.querySelector('.portrait'), n = c.querySelector('.name'), m2 = c.querySelector('.typed'), sub = c.querySelector('.sub');
    at(950, () => { go(m1,'fadeIn .1s forwards'); A.impact(0,.7); });
    at(1250, () => {
      go(face,'slam .4s cubic-bezier(.2,.8,.2,1) forwards');
      go(n,'slam .4s cubic-bezier(.2,.8,.2,1) forwards'); flash(w); A.glitch(0,.35); A.sting(.05,92);
      let i = 0;
      const tear = setInterval(() => {
        if(!run.alive || i++ > 9){ clearInterval(tear); w.style.transform = ''; return; }
        w.style.transform = i%2 ? `translateX(${(Math.random()*6-3).toFixed(1)}vw) skewX(${(Math.random()*10-5).toFixed(1)}deg)` : '';
      }, 60);
    });
    const msg = 'EN UTMANARE NÄRMAR SIG';
    at(1800, () => {
      m2.style.opacity = 1; let i = 0;
      const typer = setInterval(() => {
        if(!run.alive || i > msg.length){ clearInterval(typer); return; }
        m2.textContent = msg.slice(0, i++) + (i <= msg.length ? '█' : '');
      }, 35);
    });
    at(2700, () => go(sub,'rise .5s ease-out forwards'));
    return 4700;
  },

  hyperspeed(d, at, run){
    const w = el('div','world hs');
    const cv = el('canvas','warp',w);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const W = cv.width = Math.round(innerWidth*dpr), H = cv.height = Math.round(innerHeight*dpr);
    const c2 = cv.getContext('2d'), F = Math.max(W,H)*.5;
    const stars = Array.from({length:520}, () => ({x:(Math.random()-.5)*W*2, y:(Math.random()-.5)*H*2, z:Math.random()*W+1, h:Math.random()}));
    const HIT = 1250, start = performance.now();
    c2.fillStyle = '#0e0c0a'; c2.fillRect(0,0,W,H);
    (function f(now){
      if(!run.alive) return;
      const t = Math.max(0, performance.now() - start);
      const sp = t < HIT ? 3 + Math.pow(t/HIT,3)*110 : Math.max(2.5, 110*Math.exp(-(t-HIT)/280));
      c2.fillStyle = 'rgba(5,0,26,.32)'; c2.fillRect(0,0,W,H);
      c2.lineCap = 'round';
      for(const s of stars){
        const pz = s.z; s.z -= sp*dpr;
        if(s.z < 1){ s.z = W; s.x = (Math.random()-.5)*W*2; s.y = (Math.random()-.5)*H*2; continue; }
        const x1 = W/2 + s.x/pz*F*.25, y1 = H/2 + s.y/pz*F*.25;
        const x2 = W/2 + s.x/s.z*F*.25, y2 = H/2 + s.y/s.z*F*.25;
        const k = 1 - s.z/W;
        c2.strokeStyle = s.h < .15 ? `rgba(255,210,63,${k})` : s.h < .3 ? `rgba(120,200,255,${k})` : `rgba(255,255,255,${k})`;
        c2.lineWidth = (.4 + k*3)*dpr;
        c2.beginPath(); c2.moveTo(x1,y1); c2.lineTo(x2,y2); c2.stroke();
      }
      if(t < 4500) requestAnimationFrame(f);
    })(start);
    const ring = el('div','ring',w), ring2 = el('div','ring',w);
    const c = el('div','center',w,
      `<div class="kicker">En utmanare närmar sig</div>
       ${portrait(d.stealerPhoto)}
       <div class="name hot" style="font-size:${size(d.stealer,16,120,nameHeight(d))}">${esc(d.stealer)}</div>
       <div class="sub">${subline(d)}</div>`);
    const k = c.querySelector('.kicker'), face = c.querySelector('.portrait'), n = c.querySelector('.name'), sub = c.querySelector('.sub');
    A.riser(0, HIT/1000);
    go(n, `zoomIn ${HIT/1000}s cubic-bezier(.75,0,.85,.35) forwards`);
    at(HIT, () => {
      flash(w); shake(w); A.impact(0,1.3); A.sting(0,110);
      go(face,'slam .45s cubic-bezier(.2,.8,.2,1) forwards');
      go(ring,'ring .9s ease-out forwards'); go(ring2,'ring 1.2s .12s ease-out forwards');
    });
    at(HIT+200, () => go(k,'drop .45s cubic-bezier(.2,.9,.3,1.25) forwards'));
    at(HIT+600, () => go(sub,'rise .5s ease-out forwards'));
    return 4400;
  },

  /* Santa's sleigh crosses a starry sky and drops the stealer's name on a sign */
  sleigh(d, at){
    const w = el('div','world sl');
    for(let i=0;i<70;i++){
      const star = el('div','sl-star',w);
      star.style.left = Math.random()*100+'%'; star.style.top = Math.random()*70+'%';
      star.style.animationDelay = (Math.random()*1.5).toFixed(2)+'s';
    }
    el('div','sl-moon',w);
    el('div','sl-hills',w);
    const sleigh = el('div','sl-sleigh',w,'<span class="sl-santa">🛷</span><span class="sl-deer">🦌🦌🦌</span>');
    const trail = el('div','sl-trail',w);
    const c = el('div','center',w,
      `<div class="kicker">Tomten levererar…</div>
       ${portrait(d.stealerPhoto)}
       <div class="sl-sign"><div class="name" style="font-size:${size(d.stealer,13,110,d.stealerPhoto?16:24)}">${esc(d.stealer)}</div></div>
       <div class="sub">${subline(d)}</div>`);
    const k = c.querySelector('.kicker'), face = c.querySelector('.portrait'), sign = c.querySelector('.sl-sign'), n = c.querySelector('.name'), sub = c.querySelector('.sub');
    A.whoosh(0,1.2); A.riser(.1,1.1);
    go(sleigh,'slFly 1.6s cubic-bezier(.35,.05,.6,1) forwards');
    go(trail,'slTrail 1.6s cubic-bezier(.35,.05,.6,1) forwards');
    at(1200, () => go(k,'drop .5s cubic-bezier(.2,.9,.3,1.25) forwards'));
    at(1600, () => { go(face,'slam .45s cubic-bezier(.2,.8,.2,1) forwards'); A.impact(0,.9); });
    at(1850, () => { n.style.opacity = 1; go(sign,'slSwing 1.4s cubic-bezier(.2,.9,.3,1.3) forwards'); A.sting(0,120); shake(w); });
    at(2500, () => go(sub,'rise .5s ease-out forwards'));
    return 4600;
  },

  /* a wrapped gift shakes, the lid flies off, and the stealer pops out of it */
  gift(d, at){
    const w = el('div','world gf');
    const box = el('div','gf-box',w,'<div class="gf-lid"><div class="gf-bow">🎀</div></div><div class="gf-body"></div>');
    const lid = box.querySelector('.gf-lid');
    const c = el('div','center',w,
      `<div class="kicker">Öppna inte förrän på julafton!</div>
       ${portrait(d.stealerPhoto)}
       <div class="name hot" style="font-size:${size(d.stealer,15,115,nameHeight(d))}">${esc(d.stealer)}</div>
       <div class="sub">${subline(d)}</div>`);
    const k = c.querySelector('.kicker'), face = c.querySelector('.portrait'), n = c.querySelector('.name'), sub = c.querySelector('.sub');
    go(k,'drop .5s cubic-bezier(.2,.9,.3,1.25) forwards');
    A.roll(.2,1.3);
    at(300, () => go(box,'gfShake .9s ease-in-out 2'));
    at(1900, () => {
      go(lid,'gfLid 1s cubic-bezier(.2,.7,.3,1) forwards'); flash(w); confetti(w, 90);
      A.impact(0,1.3); A.sting(.05,105);
      go(box,'gfSink .9s .3s ease-in forwards');
      k.animate([{opacity:1},{opacity:0}], {duration:300, fill:'forwards'});   /* the drop animation holds it visible otherwise */
    });
    at(2050, () => go(face,'gfPop .6s cubic-bezier(.2,.9,.3,1.4) forwards'));
    at(2200, () => go(n,'gfPop .6s cubic-bezier(.2,.9,.3,1.4) forwards'));
    at(2800, () => go(sub,'rise .5s ease-out forwards'));
    at(3300, () => { n.style.opacity = 1; n.style.transform = 'none'; go(n,'pulse 1.2s ease-in-out infinite'); });
    return 4600;
  },

  /* the naughty list unrolls, names are written down, and the stealer gets the red stamp */
  naughty(d, at){
    const w = el('div','world nl');
    const others = ['Grinchen','Krampus','Kevin McCallister'];
    const scroll = el('div','nl-scroll',w,
      `<div class="nl-title">Stygga listan</div>
       ${others.map(o => `<div class="nl-row">${esc(o)}</div>`).join('')}
       <div class="nl-row nl-thief">${d.stealerPhoto ? chip(d.stealerPhoto) : ''}<span class="nl-name">${esc(d.stealer)}</span><div class="nl-stamp">STYGG</div></div>
       <div class="sub nl-sub">${subline(d)}</div>`);
    const rows = [...scroll.querySelectorAll('.nl-row')], stamp = scroll.querySelector('.nl-stamp'), sub = scroll.querySelector('.nl-sub');
    A.whoosh(0,.6);
    go(scroll,'nlUnroll .8s cubic-bezier(.2,.8,.3,1) forwards');
    rows.forEach((row, i) => at(700 + i*380, () => { go(row,'nlWrite .35s ease-out forwards'); A.whoosh(0,.15); }));
    const stampAt = 700 + rows.length*380 + 250;
    at(stampAt, () => { go(stamp,'nlStamp .35s cubic-bezier(.2,.8,.2,1.2) forwards'); shake(w); A.impact(0,1.3); A.sting(.04,92); });
    at(stampAt + 500, () => go(sub,'rise .5s ease-out forwards'));
    return 4800;
  }
};
const LIST = Object.keys(ANIMS);

/* A used superpower: the user's face, the power's name slammed in gold, what it does in large letters, and a remark.
   It stays long enough to be read from the sofa. Not in ANIMS, so it is
   never drawn as a takeover. */
function superpower(d, at){
  const w = el('div','world pw');
  const rays = el('div','pw-rays',w);
  const ring = el('div','ring',w), ring2 = el('div','ring',w);
  const c = el('div','center',w,
    `<div class="kicker">Superkraft</div>
     ${portrait(d.playerPhoto)}
     <div class="name" style="font-size:${size(d.title,16,150,d.playerPhoto?18:28)}">${esc(d.title)}</div>
     <div class="sub">Åh nej, <b>${esc(d.player)}</b> använde den!</div>
     ${d.effect ? `<div class="pw-effect">${esc(d.effect)}</div>` : ''}
     ${d.detail ? `<div class="pw-detail">${esc(d.detail)}</div>` : ''}`);
  const k = c.querySelector('.kicker'), face = c.querySelector('.portrait'), n = c.querySelector('.name'),
    sub = c.querySelector('.sub'), effect = c.querySelector('.pw-effect'), detail = c.querySelector('.pw-detail');
  go(rays,'fadeIn .5s forwards, spin 40s linear infinite');
  A.riser(0,.85);
  at(120, () => go(k,'drop .45s cubic-bezier(.2,.9,.3,1.25) forwards'));
  at(500, () => { go(face,'slam .45s cubic-bezier(.2,.8,.2,1) forwards'); A.impact(0,.6); });
  at(900, () => {
    go(n,'slam .5s cubic-bezier(.2,.8,.2,1) forwards'); flash(w); shake(w);
    go(ring,'ring .9s ease-out forwards'); go(ring2,'ring 1.2s .12s ease-out forwards');
    A.impact(0,1.2); A.sting(.04,147);
  });
  at(1400, () => go(sub,'rise .5s ease-out forwards'));
  at(1800, () => go(effect,'rise .5s ease-out forwards'));
  at(2600, () => go(detail,'rise .5s ease-out forwards'));
  /* the pulse replaces the slam and its final opacity: pin the name visible first */
  at(2400, () => { n.style.opacity = 1; go(n,'pulse 1.2s ease-in-out infinite'); });
  return 7000;
}

/* ---------------- engine ---------------- */
function finish(run){
  if(!run.alive) return;
  run.alive = false;
  run.timers.forEach(clearTimeout);
  if(current === run){ theStage().className = ''; theStage().innerHTML = ''; current = null; }
  run.resolve && run.resolve();
}
function stop(){ if(current) finish(current); }
/* the stage for one moment: whatever plays is stopped, and a click or the end fades it out */
function start(kind, build){
  stop(); A.init();
  const run = { alive:true, timers:[], kind };
  current = run;
  theStage().innerHTML = ''; theStage().className = 'on';
  const at = (ms, fn) => run.timers.push(setTimeout(() => run.alive && fn(), ms));
  return new Promise(res => {
    run.resolve = res;
    const dur = build(at, run);
    at(dur, () => { theStage().classList.add('out'); run.timers.push(setTimeout(() => finish(run), 450)); });
  });
}
function play(name='random', data={}){
  if(!ANIMS[name]) name = LIST[Math.random()*LIST.length|0];
  const d = {
    stealer: (data.stealer || '').trim() || 'Spelare ?',
    victim:  (data.victim  || '').trim(),
    gift:    (data.gift    || '').trim(),
    stealerPhoto: data.stealerPhoto || '',
    victimPhoto:  data.victimPhoto  || '',
    giftPhoto:    data.giftPhoto    || ''
  };
  return start('takeover', (at, run) => ANIMS[name](d, at, run));
}
function power(data={}){
  const title = (data.title || '').trim() || 'Superkraft';
  const d = {
    player: (data.player || '').trim() || 'någon',
    playerPhoto: data.playerPhoto || '',
    title: /[!?]$/.test(title) ? title : title + '!',
    effect: (data.effect || '').trim(),
    detail: (data.detail || '').trim()
  };
  return start('power', at => superpower(d, at));
}

const fx = {};
['whoosh','impact','glass','sting','siren','roll','glitch','riser'].forEach(name => { fx[name] = (...args) => A[name](...args); });
window.Challenger = {
  play, power, stop, list: LIST, fx, confetti,
  /* isPlaying() for anything, isPlaying('takeover') or isPlaying('power') for one kind */
  isPlaying(kind){ return current !== null && (!kind || current.kind === kind); },
  unlock(){ A.init(); return !!A.ctx; },   /* call from a click: browsers allow sound only after one */
  sound(on){ A.on = !!on; }
};
})();
