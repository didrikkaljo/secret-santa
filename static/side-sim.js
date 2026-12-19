// Bläckstrecket: the pens, their ink and the crashes. No DOM, so a test can run it in node.
// The big screen calls step() at a fixed rate and draws what it returns; the server only judges the result.
(function (root) {
  'use strict';

  const FIELD = { width: 1600, height: 900 };
  const GRID = { cols: 480, rows: 270 };
  const CELL = FIELD.width / GRID.cols;
  const RULES = {
    speed: 220,             // units a second at the start
    speedUpEvery: 5,        // seconds
    speedUp: 1.03,
    turnRate: 2.6,          // radians a second at full turn
    aimGain: 2.5,           // a tilted phone: full turn while the pen is more than 0.4 radians off its aim
    ink: 8,                 // the line's width
    penUpAtStart: 1.5,      // seconds before any ink and any crash into ink
    gapEvery: [2.5, 4],     // seconds between lifts of the pen
    gapLength: 0.25,
    ownInkGrace: 0.2,       // the pen's own newest ink does not count
    startMargin: 150,
  };
  const STEP = 1 / 120;

  // A small seeded generator, so a round can be replayed from its seed.
  function seeded(seed) {
    let s = (seed >>> 0) || 1;
    return function () {
      s ^= s << 13; s >>>= 0;
      s ^= s >>> 17;
      s ^= s << 5; s >>>= 0;
      return s / 4294967296;
    };
  }

  function newRound(playerIds, seed) {
    const random = seeded(seed);
    const centre = { x: FIELD.width / 2, y: FIELD.height / 2 };
    const pens = playerIds.map((id, index) => {
      const x = RULES.startMargin + random() * (FIELD.width - 2 * RULES.startMargin);
      const y = RULES.startMargin + random() * (FIELD.height - 2 * RULES.startMargin);
      const towardsTheMiddle = Math.atan2(centre.y - y, centre.x - x) + (random() - 0.5) * 1.2;
      return {
        id, index, x, y, angle: towardsTheMiddle, alive: true,
        nextGapAt: RULES.penUpAtStart + gapWait(random), gapUntil: 0,
      };
    });
    return {
      t: 0,
      pens,
      random,
      inkOwner: new Int8Array(GRID.cols * GRID.rows).fill(-1),
      inkAt: new Float32Array(GRID.cols * GRID.rows),
      out: [],           // groups of ids, the first out first
      over: false,
      carry: 0,
    };
  }

  function gapWait(random) {
    const [shortest, longest] = RULES.gapEvery;
    return shortest + random() * (longest - shortest);
  }

  function speedAt(t) {
    return RULES.speed * Math.pow(RULES.speedUp, Math.floor(t / RULES.speedUpEvery));
  }

  function penIsDown(pen, t) {
    const afterTheStart = t >= RULES.penUpAtStart;
    const inAGap = t < pen.gapUntil;
    return afterTheStart && !inAGap;
  }

  function stamp(state, pen) {
    const radius = RULES.ink / 2;
    const fromCol = Math.max(0, Math.floor((pen.x - radius) / CELL));
    const toCol = Math.min(GRID.cols - 1, Math.floor((pen.x + radius) / CELL));
    const fromRow = Math.max(0, Math.floor((pen.y - radius) / CELL));
    const toRow = Math.min(GRID.rows - 1, Math.floor((pen.y + radius) / CELL));
    for (let row = fromRow; row <= toRow; row++) {
      for (let col = fromCol; col <= toCol; col++) {
        const dx = (col + 0.5) * CELL - pen.x, dy = (row + 0.5) * CELL - pen.y;
        if (dx * dx + dy * dy <= radius * radius) {
          const cell = row * GRID.cols + col;
          state.inkOwner[cell] = pen.index;
          state.inkAt[cell] = state.t;
        }
      }
    }
  }

  function hitsTheEdge(x, y) {
    return x < 0 || y < 0 || x >= FIELD.width || y >= FIELD.height;
  }

  function hitsInk(state, pen, x, y) {
    if (state.t < RULES.penUpAtStart) return false;
    const cell = Math.floor(y / CELL) * GRID.cols + Math.floor(x / CELL);
    const owner = state.inkOwner[cell];
    if (owner < 0) return false;
    const isOwnFreshInk = owner === pen.index && state.t - state.inkAt[cell] < RULES.ownInkGrace;
    return !isOwnFreshInk;
  }

  // A tilted phone gives an aim, the direction it wants; the pen turns towards it no faster than a thumb could.
  function turnFor(pen, steering) {
    const isAnAim = steering !== null && typeof steering === 'object' && Number.isFinite(steering.aim);
    if (!isAnAim) return steering || 0;
    const offBy = Math.atan2(Math.sin(steering.aim - pen.angle), Math.cos(steering.aim - pen.angle));
    return Math.max(-1, Math.min(1, offBy * RULES.aimGain));
  }

  // One fixed step. `turns` is {id: -1..1, or {aim: radians}}; a pen with no entry goes straight. Returns the ids that went out.
  function tick(state, turns) {
    if (state.over) return [];
    state.t += STEP;
    const distance = speedAt(state.t) * STEP;
    const outNow = [];
    const alive = state.pens.filter(pen => pen.alive);
    for (const pen of alive) {
      pen.angle += turnFor(pen, turns[pen.id]) * RULES.turnRate * STEP;
      pen.x += Math.cos(pen.angle) * distance;
      pen.y += Math.sin(pen.angle) * distance;
      if (state.t >= pen.nextGapAt) {
        pen.gapUntil = state.t + RULES.gapLength;
        pen.nextGapAt = pen.gapUntil + gapWait(state.random);
      }
    }
    // Crashes are judged before anyone inks this step, so two pens meeting head on go out together.
    for (const pen of alive) {
      const ahead = { x: pen.x + Math.cos(pen.angle) * RULES.ink / 2, y: pen.y + Math.sin(pen.angle) * RULES.ink / 2 };
      if (hitsTheEdge(ahead.x, ahead.y) || hitsInk(state, pen, ahead.x, ahead.y)) outNow.push(pen);
    }
    for (const pen of alive) {
      if (!outNow.includes(pen) && penIsDown(pen, state.t)) stamp(state, pen);
    }
    for (const pen of outNow) pen.alive = false;
    if (outNow.length) state.out.push(outNow.map(pen => pen.id));
    const stillIn = state.pens.filter(pen => pen.alive);
    if (stillIn.length <= 1) {
      if (stillIn.length === 1) state.out.push([stillIn[0].id]);
      state.over = true;
    }
    return outNow.map(pen => pen.id);
  }

  // Runs as many fixed steps as `seconds` holds, carrying the remainder to the next call.
  function step(state, turns, seconds) {
    const out = [];
    state.carry += Math.min(seconds, 0.25);
    while (state.carry >= STEP && !state.over) {
      state.carry -= STEP;
      out.push(...tick(state, turns));
    }
    return out;
  }

  const api = { FIELD, GRID, RULES, STEP, newRound, step, tick, penIsDown, speedAt };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.SideSim = api;
})(this);
