// SKY1 (#1236): the map at 360°, drawn — the SVG of what infra_sky.js decides. Built once per shape (the tiles, the
// lanes, the satellites), then updated in place at each refresh, so that its motion never restarts: the planets
// turn (still under the pointer, never under `prefers-reduced-motion`), the lines are kept from frame to frame.
// Every text goes in by textContent: nothing from outside is written as markup here. The page gives the model and
// is told the focus (a hover, a pin), which it shows in its panel — the tile itself, as everywhere.
//
// The model: { mode, tiles: [InfraSky tiles], lanes, sectors: { <key>: { label, out, own } },
//   backends: { d: [{ id, name, err }], p: [...], r: [...] }, watch: <the watch's cards>,
//   heartOf: () => { tone, short, beat } (the watch's beat, console.js watchSaid), reduced: bool,
//   watchOpen: () => void (the page's « The watch »: its cards, SKY16 — the drawing never knows glorfindel.js),
//   faults: [{ key, mods: ['d' | 'p' | 'r', ...], word }] (Glorfindel's own, GRD2),
//   keepOff: () => [{ left, top, right, bottom, arc }] (SKY25: the lists over the sky, on the screen — `arc`, clipped
//   at the arc: inside it, the sky shows) }.
// A focus: { a: <a tile's key> } | { s: <a body's id> } | { b: <a satellite's id> } | { m: 'd' | 'p' | 'r' } | { g: 1 }
// (Glorfindel's centre: its faults, GRD2) | null. A tile's `health` (IDT1, SKY16): '' | 'silent' | 'error' (the watch's
// Entra ID or control plane, its logs silent or its read in error) — its core grey or red first, as its dot in the table.
const InfraSkyDraw = (() => {
  const NS = 'http://www.w3.org/2000/svg';
  const S = InfraSky, G = S.G, MODS = [['d', 'DETECT'], ['p', 'PROTECT'], ['r', 'RECOVER']];
  let svg = null, L = {}, M = null, laid = null, sats = {}, laneIx = {}, tileBy = new Map(), bodyOf = new Map();
  let hover = null, pin = null, tau = 0, last = null, raf = 0, shape = '', onFocus = () => {};
  let FC = 1, onPlace = () => {};                // SKY4: the centre's scale (InfraSky.size); told when the bodies move
  let lastBeat = '', heartAt = 0;               // SKY2: the watch's last beat seen (its `since`), the last second the heart was drawn
  const grow = new Map(), LINKS = new Map();
  let gen = 0;
  let KEEP = null;                              // SKY25: the lists, in the drawing's units (InfraSky.fitName's keep)
  let KEEPN = null;                             // SKY25: and the sectors' words — what a name keeps off
  const FULL = new Map();                       // SKY25: a text that may be cut, its whole words
  const C = n => (getComputedStyle(document.documentElement).getPropertyValue('--' + n) || '').trim() || '#888';
  // Every attribute by its name written here (the console's escaping guard reads each one): none is a handler, a URL
  // or a link; another name is left out.
  function put(e, k, v) {
    v = String(v);
    switch (k) {
      case 'viewBox': e.setAttribute('viewBox', v); break;
      case 'class': e.setAttribute('class', v); break;
      case 'role': e.setAttribute('role', v); break;
      case 'aria-label': e.setAttribute('aria-label', v); break;
      case 'cx': e.setAttribute('cx', v); break;
      case 'cy': e.setAttribute('cy', v); break;
      case 'r': e.setAttribute('r', v); break;
      case 'fill': e.setAttribute('fill', v); break;
      case 'opacity': e.setAttribute('opacity', v); break;
      case 'x1': e.setAttribute('x1', v); break;
      case 'y1': e.setAttribute('y1', v); break;
      case 'x2': e.setAttribute('x2', v); break;
      case 'y2': e.setAttribute('y2', v); break;
      case 'stroke': e.setAttribute('stroke', v); break;
      case 'stroke-width': e.setAttribute('stroke-width', v); break;
      case 'stroke-dasharray': e.setAttribute('stroke-dasharray', v); break;
      case 'd': e.setAttribute('d', v); break;
      case 'tabindex': e.setAttribute('tabindex', v); break;
      case 'data-b': e.setAttribute('data-b', v); break;
      case 'data-m': e.setAttribute('data-m', v); break;
      case 'data-g': e.setAttribute('data-g', v); break;
      case 'data-s': e.setAttribute('data-s', v); break;
      case 'data-a': e.setAttribute('data-a', v); break;
      case 'data-ring': e.setAttribute('data-ring', v); break;
      case 'data-core': e.setAttribute('data-core', v); break;
      case 'data-glow': e.setAttribute('data-glow', v); break;
      case 'data-h': e.setAttribute('data-h', v); break;
      case 'data-label': e.setAttribute('data-label', v); break;
      case 'data-w': e.setAttribute('data-w', v); break;
      case 'fill-opacity': e.setAttribute('fill-opacity', v); break;
      case 'font-family': e.setAttribute('font-family', v); break;
      case 'font-size': e.setAttribute('font-size', v); break;
      case 'font-weight': e.setAttribute('font-weight', v); break;
      case 'text-anchor': e.setAttribute('text-anchor', v); break;
      case 'paint-order': e.setAttribute('paint-order', v); break;
      case 'stroke-linejoin': e.setAttribute('stroke-linejoin', v); break;
      case 'stroke-linecap': e.setAttribute('stroke-linecap', v); break;
      case 'letter-spacing': e.setAttribute('letter-spacing', v); break;
      case 'attributeName': e.setAttribute('attributeName', v); break;
      case 'from': e.setAttribute('from', v); break;
      case 'to': e.setAttribute('to', v); break;
      case 'dur': e.setAttribute('dur', v); break;
      case 'begin': e.setAttribute('begin', v); break;
      case 'repeatCount': e.setAttribute('repeatCount', v); break;
      case 'values': e.setAttribute('values', v); break;
      case 'x': e.setAttribute('x', v); break;
      case 'y': e.setAttribute('y', v); break;
      case 'transform': e.setAttribute('transform', v); break;
      default: break;
    }
  }
  const el = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) put(e, k, v);
    if (parent) parent.appendChild(e);
    return e;
  };
  // A name along an arc, letter by letter, each turned to the arc — the right way up below (no textPath: no link).
  function arcLabel(s, radius, mid, below, size, spacing, col, parent) {
    const step = (size * S.ADV + spacing) / radius, chars = [...String(s)], half = step * chars.length / 2;
    const g = el('g', { fill: col, 'font-family': 'JetBrains Mono, ui-monospace, monospace', 'font-size': size, 'font-weight': 700, 'text-anchor': 'middle' }, parent);
    chars.forEach((ch, i) => {
      const a = below ? mid + half - (i + 0.5) * step : mid - half + (i + 0.5) * step;
      const [x, y] = S.polar(a, radius), deg = (a * 180 / Math.PI) + (below ? -90 : 90);
      el('text', { x: x.toFixed(1), y: y.toFixed(1), transform: `rotate(${deg.toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)})` }, g).textContent = ch;
    });
    return g;
  }
  const label = (x, y, s, col, size, weight, anchor, parent, extra = {}) => {
    const e = el('text', { x, y, fill: col, 'font-family': 'JetBrains Mono, ui-monospace, monospace', 'font-size': size,
      'font-weight': weight, 'text-anchor': anchor, stroke: C('bg'), 'stroke-width': 3.5, 'paint-order': 'stroke',
      'stroke-linejoin': 'round', ...extra }, parent);
    e.textContent = s;
    return e;
  };
  const focusNow = () => pin || hover;
  const grouped = () => M && M.mode !== 'none';

  function mount(slot, model, focusCb, placeCb) {
    M = model;
    if (focusCb) onFocus = focusCb;
    if (placeCb) onPlace = placeCb;
    if (!svg) {
      svg = el('svg', { viewBox: `0 0 ${G.W} ${G.H}`, class: 'sky-svg', role: 'img', 'aria-label': 'The infrastructure at 360°' });
      listen();
    }
    if (svg.parentNode !== slot) slot.appendChild(svg);
    tileBy = new Map(M.tiles.map(t => [t.key, t]));
    // Its shape: what the build draws once — the tiles, whether they are out of reach and the satellite they are (SKY13),
    // the lanes and their names (SUBN1's may come after the first draw), the sectors, the satellites.
    const key = JSON.stringify([M.mode, M.tiles.map(t => [t.key, !!t.out, t.sat || '']), (M.lanes || []).map(l => [l.key, l.label, !!l.out]),
      Object.entries(M.sectors || {}).map(([k, v]) => [k, v.label, !!v.out]), MODS.map(([m]) => (M.backends[m] || []).map(b => [b.id, b.name, !!b.err]))]);
    if (key !== shape) { shape = key; build(); }
    if (focusNow()?.a && !tileBy.has(focusNow().a)) { hover = pin = null; }
    KEEP = KEEPN = keepNow();
    paint(); place(); rings(); keepClear(); lines(); onPlace();
    if (!raf && typeof requestAnimationFrame === 'function') raf = requestAnimationFrame(frame);
  }

  // ── Built once per shape ────────────────────────────────────────────────────────────────────────────────
  function build() {
    svg.replaceChildren(); LINKS.clear(); grow.clear(); FULL.clear();
    FC = S.size(M.tiles.length);                  // SKY4: larger for a small estate, tighter for a large one
    for (const k of ['sky', 'sectors', 'links', 'figure', 'suns', 'stars']) L[k] = el('g', { class: 'sky-' + k }, svg);
    let seed = 5; const rnd = () => (seed = (seed * 9301 + 49297) % 233280) / 233280;
    for (let i = 0; i < 120; i++) el('circle', { cx: (rnd() * G.W).toFixed(1), cy: (rnd() * G.H).toFixed(1), r: (rnd() * 1.2 + 0.3).toFixed(2), fill: C('dim'), opacity: (rnd() * 0.3 + 0.08).toFixed(2) }, L.sky);
    const list = S.bodies(M.tiles, M.lanes, M.mode);
    const lay = sides => {
      laid = S.layout(list, undefined, sides);
      bodyOf = new Map();
      for (const b of laid.bodies) (b.lone ? [b.lone] : [...b.planets, ...(b.self ? [b.self] : [])]).forEach(k => bodyOf.set(k, b));
      // The satellites, sized by what they serve. SKY20: side by side as their tiles stand — never by size: the
      // capture's lines no longer cross (SKY21: an order limits crossings, never forbids them — one that serves both
      // sides crosses another whatever the order).
      return S.facing(Object.fromEntries(MODS.map(([m]) => [m, S.satellites(M.backends[m] || [], served)])), M.tiles, bodyOf);
    };
    const served = id => M.tiles.filter(t => t.law === id || t.nsg === id || t.vault === id).length;
    let mods = lay(null);
    // SKY25: a sector out of reach beside the tenant's, on the side of the workspaces that watch it — laid again. Moved,
    // it may turn them the other way (facing: a workspace stands where its tiles are): then the other side, if they
    // stay there; none that holds (measured, « none » on the bench's sample: they swap each time), the first.
    const sides = S.reachSides(laid.sectors, mods.d, M.tiles);
    if (Object.keys(sides).length) {
      mods = lay(sides);
      const again = S.reachSides(laid.sectors, mods.d, M.tiles);
      if (JSON.stringify(again) !== JSON.stringify(sides)) {
        const alt = lay(again);
        if (JSON.stringify(S.reachSides(laid.sectors, alt.d, M.tiles)) === JSON.stringify(again)) mods = alt;
        else mods = lay(sides);
      }
    }
    // The sectors: an arc and a name per subscription, the name along its arc (the right way up below) — SKY25: placed
    // where no list covers it (rings).
    const RO = grouped() ? G.RS : G.RA;
    L.ring = [];
    laid.sectors.forEach(s => {
      const info = (M.sectors || {})[s.key] || { label: s.key };
      const r = S.arcR(), big = s.a1 - s.a0 > Math.PI ? 1 : 0, col = info.out ? C('dim') : C('blue');
      const [x1, y1] = S.polar(s.a0, r), [x2, y2] = S.polar(s.a1, r);
      const arc = `M${x1},${y1} A${r},${r} 0 ${big} 1 ${x2},${y2}`;
      el('path', { d: arc, fill: 'none', stroke: col, 'stroke-width': 1.2, opacity: 0.6, 'stroke-dasharray': info.out ? '5 5' : 'none' }, L.sectors);
      // SKY25 (second review): the name whole on hover on its arc too — its letters cut, or none where its sector has no
      // room; a stroke the eye does not see, wide enough for the pointer.
      const hit = el('path', { d: arc, fill: 'none', stroke: 'transparent', 'stroke-width': 14, class: 'sky-arc' }, L.sectors);
      el('title', {}, hit).textContent = String(info.label || '');
      const below = Math.sin((s.a0 + s.a1) / 2) > 0, rt = r + (below ? 20 : 9);   // SKY8: their names follow the arc
      L.ring.push({ s, rt, below, col, whole: String(info.label || ''), text: String(info.label || '').toUpperCase(), mid: NaN, shown: null, g: null });
    });
    el('circle', { cx: G.cx, cy: G.cy, r: RO, fill: 'none', stroke: C('border'), 'stroke-dasharray': '2 7', opacity: 0.5 }, L.sectors);
    // Then Glorfindel's ring in three arcs, their names along them.
    sats = S.placeSatellites(mods);
    laneIx = {}; Object.keys(sats).forEach((id, i) => { laneIx[id] = i; });
    L.bsub = {}; L.bcore = {}; L.bname = {}; L.bring = {}; L.bplaces = {};
    for (const [id, b] of Object.entries(sats)) {
      const [x, y] = b.at, a = Math.atan2(y - G.cy, x - G.cx), [sx, sy] = S.polar(a, G.RG + 4), col = C(S.COLOR[b.mod]);
      el('line', { x1: sx, y1: sy, x2: x, y2: y, stroke: col, 'stroke-width': 1.4, opacity: 0.55 }, L.figure);
      const g = el('g', { 'data-b': id, class: 'sky-sat', tabindex: 0 }, L.figure);
      el('title', {}, g).textContent = b.more ? `${b.more.length} more` : b.name;
      el('circle', { cx: x, cy: y, r: b.r + 8, fill: 'transparent' }, g);
      el('circle', { cx: x, cy: y, r: b.r + 4, fill: col, opacity: 0.12 }, g);
      L.bring[id] = el('circle', { cx: x, cy: y, r: b.r, fill: C('bg'), stroke: b.err ? C('red') : col, 'stroke-width': 2.4, 'data-ring': 1 }, g);
      // SKY13: its core, painted — the NSG's own card in the tone of any body; its module's colour at rest.
      L.bcore[id] = el('circle', { cx: x, cy: y, r: b.r * 0.42, fill: col, 'data-core': 1 }, g);
      const ux = (x - G.cx) / G.RB, uy = (y - G.cy) / G.RB, o = b.r + 8, ly = y + uy * o + 4 + (uy < -0.5 ? -4 : uy > 0.5 ? 6 : 0);
      const anchor = Math.abs(ux) < 0.35 ? 'middle' : ux > 0 ? 'start' : 'end';
      // Side by side over the ring (DETECT's workspaces), each away from its neighbour: never one over the other — its
      // name as the line under it (SKY11, #1435: the names were centred, and touched), a lone one at the top centred.
      const side = anchor !== 'middle' ? anchor : ux < -0.02 ? 'end' : ux > 0.02 ? 'start' : 'middle';
      const sx2 = x + ux * o + (side === anchor ? 0 : side === 'start' ? -6 : 6);
      L.bname[id] = label(sx2, ly, b.name, col, 11, 700, side, g);
      // SKY4: what its module's block says of it, under its name (above, for a satellite over the ring): the card is
      // closed at rest.
      const sy2 = uy < -0.5 ? ly - 13 : ly + 12;
      L.bsub[id] = label(sx2, sy2, '', C('dim'), 9, 600, side, g);
      L.bplaces[id] = S.labelPlaces({ nx: sx2, ny: ly, sx: sx2, sy: sy2, an: side }, { cx: x, cy: y, r: b.r });   // SKY17
    }
    el('circle', { cx: G.cx, cy: G.cy, r: G.RG, fill: C('bg') }, L.figure);
    L.alarm = el('g', {}, L.figure);
    L.mod = {}; L.arc = {}; L.name = {}; L.fault = {};
    for (const [m, name] of MODS) {
      const g = el('g', { 'data-m': m, class: 'sky-mod', tabindex: 0 }, L.figure);
      const a0 = S.ANG[m] - Math.PI / 3 + 0.07, a1 = S.ANG[m] + Math.PI / 3 - 0.07;
      const [x0, y0] = S.polar(a0, G.RG), [x1, y1] = S.polar(a1, G.RG), d = `M${x0},${y0} A${G.RG},${G.RG} 0 0 1 ${x1},${y1}`;
      el('path', { d, fill: 'none', stroke: 'transparent', 'stroke-width': 34 }, g);
      L.arc[m] = el('path', { d, fill: 'none', stroke: C(S.COLOR[m]), 'stroke-width': 7, 'stroke-linecap': 'round' }, g);
      const below = Math.sin(S.ANG[m]) > 0;
      L.name[m] = arcLabel(name, below ? G.RG + 22 : G.RG + 12, S.ANG[m], below, 11, 3, C(S.COLOR[m]), g);
      // GRD2 (E′): clicked, the module's label carries its fault — DETECT's, on one line in its place (« DETECT · ⚠
      // inert, no backend »); PROTECT's and RECOVER's, beside their name, outward — never over its letters, which follow
      // the arc (measured in Chromium: centred under it, they crossed). Empty at rest.
      const out = Math.cos(S.ANG[m]) > 0 ? 'start' : 'end', [fx, fy] = below ? S.polar(S.ANG[m], G.RG + 52) : [G.cx, G.cy - G.RG - 12];
      L.fault[m] = label(fx, fy, '', C(S.COLOR[m]), 10.5, 700, below ? out : 'middle', g);
      L.mod[m] = g;
    }
    // SKY2: the heart is the watch — its tone, its age under the name, a beat at each of its beats.
    L.core = el('circle', { cx: G.cx, cy: G.cy, r: Math.round(17 * FC), fill: C('dim'), class: 'sky-heart' }, L.figure);
    label(G.cx, G.cy + Math.round(38 * FC), 'GLORFINDEL', C('blue'), Math.round(11 * Math.min(FC, 1.25)), 700, 'middle', L.figure, { 'letter-spacing': 2 });
    L.heart = label(G.cx, G.cy + Math.round(38 * FC) + 15, '', C('dim'), 9.5, 600, 'middle', L.figure);
    lastBeat = ''; heartAt = 0;
    // GRD2 (E1): Glorfindel's own faults counted on its heart, in orange — the heart's colour stays the watch's beat.
    const br = Math.max(8, Math.round(9 * FC)), bx = G.cx + Math.round(15 * FC), by = G.cy - Math.round(15 * FC);
    L.badge = el('g', { 'data-g': 1, class: 'sky-badge', tabindex: 0, role: 'button', 'aria-label': '' }, L.figure);
    el('circle', { cx: bx, cy: by, r: br + 6, fill: 'transparent' }, L.badge);         // the pointer's reach
    el('circle', { cx: bx, cy: by, r: br, fill: C('orange'), stroke: C('bg'), 'stroke-width': 2.5, class: 'sky-pulse' }, L.badge);
    L.badgeN = el('text', { x: bx, y: by + 3.5, fill: C('bg'), 'font-family': 'JetBrains Mono, ui-monospace, monospace', 'font-size': 10, 'font-weight': 800, 'text-anchor': 'middle' }, L.badge);
    L.watch = label(G.cx, G.cy - G.RG - 46, '', C('red'), 10.5, 700, 'middle', L.figure, { 'data-w': 1, class: 'sky-watch' });
    // The suns, a system each: its orbit, its glow, its core. SKY11 (#1435; Jonathan 01/12, on a mockup): no ring — its
    // planets speak for themselves, its line says them in words; its core the group itself (its own card, when grouped by
    // resource group), in the tone of any body: green at rest. Painted at each refresh.
    L.sun = {};
    for (const b of laid.bodies.filter(x => x.planets.length)) {
      const [x, y] = b.pos, g = el('g', { 'data-s': b.id, class: 'sky-sun', tabindex: 0 }, L.suns);
      el('circle', { cx: x, cy: y, r: b.pr + 6, fill: 'transparent' }, g);   // SKY3: the pointer's reach, its orbit — no more
      el('circle', { cx: x, cy: y, r: b.pr, fill: 'none', stroke: C('border'), 'stroke-dasharray': b.out ? '3 5' : '2 4', opacity: 0.9 }, g);
      const glow = el('circle', { cx: x, cy: y, r: b.rs * 2.5 }, g);
      const heart = el('circle', { cx: x, cy: y, r: b.rs, 'fill-opacity': b.out ? 0.35 : 1, 'data-core': 1 }, g);
      const whole = String(b.label || '').replace(/ · .*$/, ''), name = label(x, y + b.pr + 20, '', b.out ? C('dim') : C('text'), 10.5, 700, 'middle', g);
      const tip = el('title', {}, g);                                           // SKY25: whole on hover, cut or not —
      tip.textContent = whole;                                                  // its line under it, at each paint
      FULL.set(name, whole);
      L.sun[b.id] = { g, glow, heart, name, tip, sub: label(x, y + b.pr + 32, '', C('dim'), 9, 600, 'middle', g) };
    }
    // The tiles: a star, a planet, a lone body — a group each, moved by its transform; the group that is its sun, the
    // NSG that is its satellite (SKY13), none.
    L.star = {};
    for (const t of M.tiles) {
      if (bodyOf.get(t.key)?.self === t.key || t.sat) continue;
      const g = el('g', { 'data-a': t.key, class: 'sky-star', tabindex: 0 }, L.stars);
      el('circle', { r: 16, fill: 'transparent' }, g);
      el('circle', { r: 17, opacity: 0, 'data-glow': 1 }, g);
      [['d', 0], ['p', 1], ['r', 2]].forEach(([k, m]) => {
        const a0 = -Math.PI / 2 + m * 2 * Math.PI / 3 + 0.28, a1 = a0 + 2 * Math.PI / 3 - 0.56, rr = 11;
        el('path', { d: `M${Math.cos(a0) * rr},${Math.sin(a0) * rr} A${rr},${rr} 0 0 1 ${Math.cos(a1) * rr},${Math.sin(a1) * rr}`, fill: 'none', 'stroke-width': 2, 'data-h': k }, g);
      });
      el('circle', { r: 6.5, 'data-core': 1 }, g);
      // SKY7 (Jonathan 27/11, « Le nom entier partout »): its Azure name, as the bubble, To judge and the card say it.
      label(17, 4, String(t.name || t.key), t.out ? C('dim') : C('text'), 10, 600, 'start', g, { 'data-label': 1 });
      el('title', {}, g).textContent = String(t.name || t.key);               // SKY25: whole on hover, cut or not
      L.star[t.key] = g;
    }
  }

  // ── Painted at each refresh: colours, halos, what a hover dims, the watch's waves ─────────────────────────
  const served = f => S.served(f, M.tiles, laid.bodies, id => S.satOf(id, sats));
  const core = t => (t.out || t.health === 'silent' ? C('dim') : t.health === 'error' ? C('red')     // SKY16: its health first (IDT1)
    : C({ red: 'red', orange: 'orange', green: 'green', wait: 'purple', verdict: 'blue', quiet: 'green' }[S.TONE(t.s)]));
  function paint() {
    const f = focusNow(), on = served(f);
    for (const t of M.tiles) {
      const g = L.star[t.key]; if (!g) continue;
      g.style.opacity = on && !on.has(t.key) ? '0.28' : '1';
      const c = g.querySelector('[data-core]');
      c.setAttribute('fill', core(t)); c.setAttribute('class', t.s.r === 'restoring' ? 'sky-pulse' : '');
      if (t.out) { c.setAttribute('fill-opacity', '0.35'); c.setAttribute('stroke', C('dim')); c.setAttribute('stroke-dasharray', '2 2'); }
      g.querySelectorAll('[data-h]').forEach(h => {
        const k = h.dataset.h, reach = k === 'd' ? !!t.s.d : !t.out && (k === 'p' ? !!t.s.p : t.s.r === 'protected' || t.s.r === 'restoring');
        h.setAttribute('stroke', reach ? C(S.COLOR[k]) : 'transparent'); h.setAttribute('opacity', reach ? '0.7' : '0');
      });
      // SKY8 (Jonathan 27/11): a tile of its own (Entra ID, the control plane) glows as a lone body in every view.
      const lone = (grouped() || !!t.own) && !!bodyOf.get(t.key)?.lone, glow = g.querySelector('[data-glow]');
      glow.setAttribute('fill', core(t)); glow.setAttribute('opacity', lone ? '0.14' : '0');
    }
    for (const [id, sun] of Object.entries(L.sun)) {
      const b = laid.bodies.find(x => x.id === id), self = b.self ? tileBy.get(b.self) : null;
      // SKY11: its core and its glow in the group's own tone (blue, its card waiting for a verdict); without one, green.
      const tone = self ? core(self) : b.out ? C('dim') : C('green');
      sun.heart.setAttribute('fill', tone); sun.glow.setAttribute('fill', tone);
      sun.glow.setAttribute('opacity', b.out ? '0.05' : self && S.RANK(self.s) ? '0.16' : '0.1');
      const words = S.said(b.planets.map(k => tileBy.get(k)).filter(Boolean));
      if (self && S.said([self]).length) words.push('the group: ' + S.said([self]).join(' · '));
      const sub = `${b.planets.length} resource${b.planets.length > 1 ? 's' : ''}${words.map(w => ' · ' + w).join('')}${b.out ? ' · out of reach' : ''}`;
      fit(sun.name); fit(sun.sub, sub);                                        // SKY25: cut where a list covers them
      const tip = `${FULL.get(sun.name) || ''}\n${sub}`;                        // both whole on hover (review)
      if (sun.tip.textContent !== tip) sun.tip.textContent = tip;
      sun.g.style.opacity = !f || (f.s ? f.s === id : f.a ? bodyOf.get(f.a) === b : [...b.planets, b.self].some(k => on && on.has(k))) ? '1' : '0.3';
    }
    svg.querySelectorAll('[data-b]').forEach(g => {
      const b = sats[g.dataset.b];
      g.style.opacity = f && ((f.b && f.b !== g.dataset.b) || (f.m && b && b.mod !== f.m)) ? '0.35' : '1';
    });
    // SKY13 (Jonathan 02/12, on a mockup): a satellite that is an NSG's own tile says its card in its core, as any body
    // does — blue a verdict waits, purple another card —; its ring stays its module's.
    for (const [id, c] of Object.entries(L.bcore || {})) {
      const t = S.satSelf(M.tiles, id, k => S.satOf(k, sats)), b = sats[id];
      const tone = t && S.RANK(t.s || {}) ? core(t) : C(S.COLOR[(b || {}).mod]);
      if (c.getAttribute('fill') !== tone) c.setAttribute('fill', tone);
    }
    for (const [m, g] of Object.entries(L.mod)) g.style.opacity = f && f.m && f.m !== m ? '0.35' : '1';
    faults();
    // The watch's own cards: red waves from the white core out to its border — two for a card, three for more.
    const n = M.watch ? Math.min(3, M.watch + 1) : 0;
    if (L.alarm.dataset.n !== String(n)) {
      L.alarm.dataset.n = String(n); L.alarm.replaceChildren();
      for (let i = 0; i < n; i++) {
        const r0 = Math.round(17 * FC);
        const c = el('circle', { cx: G.cx, cy: G.cy, r: M.reduced ? Math.round(42 * FC) : r0, fill: 'none', stroke: C('red'), 'stroke-width': 2.6 }, L.alarm);
        if (M.reduced) continue;
        const begin = `${(-i * 1.8 / n).toFixed(2)}s`;
        el('animate', { attributeName: 'r', from: r0, to: G.RG - 7, dur: '1.8s', begin, repeatCount: 'indefinite' }, c);
        el('animate', { attributeName: 'opacity', values: '0.95;0.6;0', dur: '1.8s', begin, repeatCount: 'indefinite' }, c);
      }
    }
    // SKY12 (#1456; Jonathan 02/12, on a mockup): named, never only counted — none of them is ever to judge. SKY16 (#1854;
    // Jonathan 07/12, « le libellé et le cœur »): a button that opens them, at the pointer and at the keyboard; without a
    // card, neither a word nor a target to focus.
    const said = M.watch ? (M.watchSaid ? `the watch: ${M.watchSaid}` : `${M.watch} card${M.watch > 1 ? 's' : ''} of the watch`) : '';
    L.watch.textContent = said ? `⚠ ${said}` : '';
    // Set, never removed (the drawing's one way): empty, out of the keyboard's way (-1) and nothing to say.
    L.watch.setAttribute('tabindex', said ? 0 : -1);
    L.watch.setAttribute('role', said ? 'button' : 'presentation');
    L.watch.setAttribute('aria-label', said ? `${said}: open the watch's cards` : '');
    const subs = new Map(MODS.flatMap(([m]) => (M.backends[m] || []).map(b => [b.id, String(b.sub || '')])));
    for (const [id, e] of Object.entries(L.bsub || {})) { const t = subs.get(id) || ''; if (e.textContent !== t) e.textContent = t; }
    heart();
  }
  // GRD2 (#1365; Jonathan 30/11, on mockups, « E1 au repos, E′ au clic »). At rest (E1): each module a fault touches,
  // its arc dashed in its own colour; the faults counted on the heart. Clicked (E′: the badge, or an arc touched — its
  // card open): the badge gone, each touched module's label saying its fault.
  function faults() {
    const list = Array.isArray(M.faults) ? M.faults : [], hit = new Set(list.flatMap(x => x.mods));
    const open = !!pin && (pin.g === 1 || (!!pin.m && hit.has(pin.m)));
    for (const [m, name] of MODS) {
      const said = list.filter(x => x.mods.includes(m)).map(x => x.word).join(' · '), shown = open && !!said;
      L.arc[m].setAttribute('stroke-dasharray', said ? '9 7' : 'none');
      L.arc[m].setAttribute('stroke-linecap', said ? 'butt' : 'round');
      L.name[m].style.display = shown && m === 'd' ? 'none' : '';
      const t = shown ? (m === 'd' ? `${name} · ⚠ ${said}` : `⚠ ${said}`) : '';
      if (L.fault[m].textContent !== t) L.fault[m].textContent = t;
    }
    L.badge.style.display = list.length && !open ? '' : 'none';
    L.badgeN.textContent = `⚠${list.length}`;
    L.badge.setAttribute('aria-label', `${list.length} fault${list.length === 1 ? '' : 's'} of Glorfindel: open ${list.length === 1 ? 'it' : 'them'}`);
  }
  // The heart: the watch's tone, its age; a new beat of the watch, a beat of the heart (none under reduced motion).
  function heart() {
    const h = M && typeof M.heartOf === 'function' ? M.heartOf() : null;
    if (!h || !L.core) return;
    const col = C(h.tone);
    if (L.core.getAttribute('fill') !== col) L.core.setAttribute('fill', col);
    L.heart.setAttribute('fill', col); L.heart.textContent = h.short;
    if (h.beat && h.beat !== lastBeat) {
      if (lastBeat && !M.reduced) { L.core.setAttribute('class', 'sky-heart'); L.core.getBoundingClientRect(); L.core.setAttribute('class', 'sky-heart sky-beat'); }
      lastBeat = h.beat;
    }
  }

  // ── Where each tile is now, and the lines: at each refresh, and at each frame while the planets turn ───────
  function at(t) {
    if (t.sat) { const s = sats[S.satOf(t.sat, sats)]; if (s) return s.at; }   // SKY13: the NSG, its satellite
    const b = bodyOf.get(t.key);
    if (!b) return [G.cx, G.cy];
    return b.lone || b.self === t.key ? b.pos : S.planetAt(b, b.planets.indexOf(t.key), tau);
  }
  function place() {
    for (const t of M.tiles) {
      const g = L.star[t.key], b = bodyOf.get(t.key); if (!g || !b) continue;
      const [x, y] = at(t), planet = !b.lone, lone = !planet && (grouped() || !!t.own), gr = grow.get(b.id) || 0;   // SKY8
      const sc = planet ? 0.8 + 0.2 * gr : lone ? 1.8 : 1;
      g.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) scale(${sc.toFixed(3)})`;
      const lab = g.querySelector('[data-label]'), whole = String(t.name || t.key);
      let right = planet ? x >= b.pos[0] - 1 : x >= G.cx - 5;
      // SKY25: its name cut where a list or a sector's words cover it — read where the drawing puts it (its group scaled
      // by sc: 10 drawn); a star that stays put turns it the other way when it keeps more of it there — cut there as it
      // was counted (review: past the names, the satellites, Glorfindel's figure, never over them).
      const keeps = r => [...S.fitName(whole, x + (r ? 17 : -17) * sc, y + 4 * sc, 10, r ? 'start' : 'end', KEEPN)].length;
      let by = KEEPN;
      if (!planet && KEEPN && keeps(right) < [...whole].length) {
        const other = { view: KEEPN.view, rects: [...KEEPN.rects, ...names(lab)] };
        if ([...S.fitName(whole, x + (right ? -17 : 17) * sc, y + 4 * sc, 10, right ? 'end' : 'start', other)].length > keeps(right)) { right = !right; by = other; }
      }
      lab.setAttribute('x', right ? 17 : -17); lab.setAttribute('text-anchor', right ? 'start' : 'end');
      lab.setAttribute('font-size', (10 / sc).toFixed(2)); lab.setAttribute('stroke-width', (3.5 / sc).toFixed(2));
      fit(lab, whole, x + (right ? 17 : -17) * sc, y + 4 * sc, 10, right ? 'start' : 'end', by);
      lab.setAttribute('opacity', planet ? Math.max(gr, S.RANK(t.s) ? 1 : 0).toFixed(2) : '1');
    }
  }
  // SKY25 (#2189): a text the lists may cover, cut to the room it has (InfraSky.fitName) — its whole words kept
  // (FULL: `full` given, or as kept), read at its place in the drawing (given, else its own x, y, size and anchor);
  // what it keeps off, KEEPN unless given.
  function fit(e, full, x, y, size, anchor, keep = KEEPN) {
    if (!e) return;
    if (full === undefined) full = FULL.get(e) || ''; else FULL.set(e, String(full));
    const at = n => Number(e.getAttribute(n));
    const s = S.fitName(full, x ?? at('x'), y ?? at('y'), size ?? at('font-size'), anchor ?? e.getAttribute('text-anchor'), keep);
    if (e.textContent !== s) e.textContent = s;
  }
  // SKY25: the lists in the drawing's units — their rects on the screen (the page's keepOff), the svg's matrix undone;
  // its own box with them, past which nothing shows. Not drawn, or no lists given: null (nothing cut, nothing moved).
  function keepNow() {
    const got = M && typeof M.keepOff === 'function' ? M.keepOff() : null;
    const m = got && svg && typeof svg.getScreenCTM === 'function' ? svg.getScreenCTM() : null;
    const b = m && m.a && m.d ? svg.getBoundingClientRect() : null;
    if (!b || !b.width || !b.height) return null;
    const X = v => Math.round((v - m.e) / m.a * 10) / 10, Y = v => Math.round((v - m.f) / m.d * 10) / 10;
    return { rects: got.map(o => ({ x0: X(o.left), x1: X(o.right), y0: Y(o.top), y1: Y(o.bottom), disc: o.arc ? S.arcR() : 0 })),
             view: { x0: X(b.left), x1: X(b.right), y0: Y(b.top), y1: Y(b.bottom) } };
  }
  // SKY25: each sector's name where no list covers it, nor a name that stays put (a sun's, a lone star's: a planet's
  // moves; each as the lists alone leave it), nor Glorfindel's figure (its disc, DETECT · PROTECT · RECOVER, the line of
  // the watch), nor the words of a sector already laid — InfraSky.ringFit; drawn again only when its place or its text
  // changes. Where its sector leaves its words no such place, they are cut (« … », whole in its title): never one over
  // the other, never under a list. A star's name turned the other way keeps off the same (review of f882e92e7).
  function names(but) {
    const span = (n, x, y, size, anchor) => {
      const w = n * S.ADV * size;
      if (!w) return null;
      const x0 = anchor === 'end' ? x - w : anchor === 'middle' ? x - w / 2 : x;
      return { x0: x0 - 2, x1: x0 + w + 2, y0: y - 0.8 * size, y1: y + 0.3 * size, disc: 0 };
    };
    const box = (e, x, y, size, anchor) => span([...S.fitName(FULL.get(e) || '', x, y, size, anchor, KEEP)].length, x, y, size, anchor);
    const at = (e, n) => Number(e.getAttribute(n));
    const out = [];
    for (const sun of Object.values(L.sun || {})) for (const e of [sun.name, sun.sub]) out.push(box(e, at(e, 'x'), at(e, 'y'), at(e, 'font-size'), 'middle'));
    for (const b of laid.bodies) {
      if (!b.lone) continue;
      const g = L.star[b.lone], lab = g && g.querySelector('[data-label]'), t = tileBy.get(b.lone);
      if (!lab || lab === but || !t || !b.pos) continue;
      const right = lab.getAttribute('text-anchor') !== 'end', sc = grouped() || t.own ? 1.8 : 1;   // as place() puts it
      out.push(box(lab, b.pos[0] + (right ? 17 : -17) * sc, b.pos[1] + 4 * sc, 10, right ? 'start' : 'end'));
    }
    // A satellite: its ring, its name and its line as drawn (S.labelPlaces' first) — a star's name turned the other way
    // never lands on them (measured in Chromium at half a screen: over law-bench's two lines).
    for (const [id, places] of Object.entries(L.bplaces || {})) {
      const s = sats[id], p = places[0], r = s ? s.r + 4 : 0;
      if (s) out.push({ x0: s.at[0] - r, x1: s.at[0] + r, y0: s.at[1] - r, y1: s.at[1] + r, disc: 0 });
      for (const [e, x, y, size] of [[L.bname[id], p.nx, p.ny, 11], [L.bsub[id], p.sx, p.sy, 9]]) out.push(span([...(e && e.textContent || '')].length, x, y, size, p.an));
    }
    // Glorfindel's figure: its disc and its arcs, in bands of 8 units; its modules' names on their arcs; the watch's line.
    const R = G.RG + 4;
    for (let y = G.cy - R; y < G.cy + R; y += 8) {
      const d = y <= G.cy && G.cy <= y + 8 ? 0 : Math.min(Math.abs(y - G.cy), Math.abs(y + 8 - G.cy)), w = Math.sqrt(Math.max(0, R * R - d * d));
      out.push({ x0: G.cx - w, x1: G.cx + w, y0: y, y1: y + 8, disc: 0 });
    }
    for (const [m, name] of MODS) {
      const below = Math.sin(S.ANG[m]) > 0;
      out.push(...S.ringLetters(S.ANG[m], [...name].length, 11, 3, below ? G.RG + 22 : G.RG + 12, below));
    }
    if (L.watch) out.push(span([...L.watch.textContent].length, G.cx, at(L.watch, 'y'), 10.5, 'middle'));
    return out.filter(Boolean);
  }
  function rings() {
    const keep = KEEP && { view: KEEP.view, rects: [...KEEP.rects, ...names()] }, words = [];
    for (const o of L.ring || []) {
      const k = keep && { view: keep.view, rects: [...keep.rects, ...words] };
      const { mid, text } = S.ringFit(o.s.a0, o.s.a1, o.text, 10.5, 1, o.rt, o.below, k);
      words.push(...S.ringLetters(mid, [...text].length, 10.5, 1, o.rt, o.below));
      if (o.g && Math.abs(mid - o.mid) < 1e-6 && text === o.shown) continue;
      if (o.g) o.g.remove();
      o.g = arcLabel(text, o.rt, mid, o.below, 10.5, 1, o.col, L.sectors); o.mid = mid; o.shown = text;
      el('title', {}, o.g).textContent = o.whole;
    }
    const kn = KEEP && { view: KEEP.view, rects: [...KEEP.rects, ...words] };
    if (JSON.stringify(kn) === JSON.stringify(KEEPN)) return;
    KEEPN = kn;
    for (const sun of Object.values(L.sun || {})) { fit(sun.name); fit(sun.sub); }
    place();
  }
  // SKY17 (#1857; Jonathan 07/12, on a mockup): each satellite's name and line at the first of their places
  // (S.labelPlaces) where they touch nothing the sky draws, nor another's already placed; none free, as drawn. Measured
  // on the screen, at each draw, after place(): a sky that changes may turn a label to another side. What they keep
  // clear of, a list — a text to keep clear of is one more entry (SKY16: the watch's label).
  const KEEP_CLEAR = [() => Object.values(L.sun || {}).flatMap(s => [s.name, s.sub]),   // a sun's words
                      () => Object.values(L.star || {}),                                // a star and its name
                      () => Object.values(L.bring || {}),                               // the satellites' rings
                      () => [L.watch]];                                                 // SKY16: the watch's words, a button
  const boxOf = e => {
    if (!e || (e.tagName === 'text' && !e.textContent)) return null;
    const r = e.getBoundingClientRect();
    return r && r.width ? r : null;                 // not drawn (a hidden sky): nothing measured, nothing moves
  };
  function keepClear() {
    const taken = KEEP_CLEAR.flatMap(f => f()).map(boxOf).filter(Boolean);
    for (const [id, places] of Object.entries(L.bplaces || {})) {
      const name = L.bname[id], sub = L.bsub[id];
      const at = p => {
        for (const [e, x, y] of [[name, p.nx, p.ny], [sub, p.sx, p.sy]]) {
          e.setAttribute('x', x); e.setAttribute('y', y); e.setAttribute('text-anchor', p.an);
        }
        return [boxOf(name), boxOf(sub)].filter(Boolean);
      };
      taken.push(...at(S.freePlace(places, at, taken)));
    }
  }
  function from(id, mod) {
    const sat = id && !id.endsWith(':arc') ? S.satOf(id, sats) : '';
    if (sat) return { p: sats[sat].at, lane: S.laneOf(laneIx[sat], grouped()), sat, ring: false };
    const m = mod || id.split(':')[0];
    return { p: S.polar(S.ANG[m] || 0, G.RG + 4), lane: S.laneOf(0, grouped()), sat: m + ':arc', ring: true };   // SKY11: from the ring
  }
  // A line kept from frame to frame: its animation runs on, only its path follows.
  function line(key, a) {
    let p = LINKS.get(key);
    if (!p) { p = el('path', { fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }, L.links); LINKS.set(key, p); }
    if (p.getAttribute('d') !== a.d) p.setAttribute('d', a.d);
    if (p.getAttribute('stroke') !== a.stroke) p.setAttribute('stroke', a.stroke);
    if (p.getAttribute('stroke-width') !== String(a.width)) p.setAttribute('stroke-width', String(a.width));
    if (p.getAttribute('opacity') !== String(a.opacity)) p.setAttribute('opacity', String(a.opacity));
    if ((p.getAttribute('class') || '') !== a.cls) p.setAttribute('class', a.cls);
    p.dataset.gen = String(gen);
  }
  function lines() {
    gen++;
    const f = focusNow(), on = served(f);
    for (const t of M.tiles) {
      const mine = !!f && f.a === t.key, here = !!(on && on.has(t.key)), b = bodyOf.get(t.key), planet = !!b && !b.lone && b.self !== t.key;
      for (const l of S.linesOf(t, mine || (here && !(grouped() && planet)))) {
        const src = from(l.from);
        if (t.sat && src.sat === S.satOf(t.sat, sats)) continue;   // SKY13: from itself — its line says it
        const lit = S.lit(f, mine, here, src.sat, (sats[src.sat] || {}).mod);
        if (!lit && l.faint) continue;
        // LEG2 (its relecture): its stroke in its key, and a step of its own when it waits — a line waiting never lost
        // under the line done of its colour (an isolation, its check that failed; a block, another to approve).
        const to = at(t), sh = (S.SHIFT[l.c] || 0) + (l.wait ? S.SHIFT.wait : 0);
        const pts = planet ? S.intoSystem(src.p, b.pos, b.pr, to, src.lane, sh, src.ring) : S.route(src.p, to, src.lane, sh, src.ring);
        line(`${t.key}|${src.sat}|${l.c}|${l.wait ? 'w' : l.pulse ? 'p' : 's'}`, { d: S.toPath(pts), stroke: C(l.c), width: l.faint ? 1.4 : 2.6,
          opacity: !lit ? 0.08 : l.faint ? 0.55 : 0.95, cls: l.wait ? 'sky-flow' : l.pulse ? 'sky-pulse' : '' });
      }
    }
    // Among the systems, a hover's quiet lines go to the sun: one per satellite, as thick as what it serves.
    if (grouped() && f && !f.a) for (const b of laid.bodies.filter(x => x.planets.length)) {
      if (f.s && f.s !== b.id) continue;
      const by = new Map();
      for (const k of b.planets) for (const l of S.linesOf(tileBy.get(k), true)) {
        const src = from(l.from), x = by.get(src.sat) || { n: 0, c: S.COLOR[(sats[src.sat] || {}).mod || src.sat.split(':')[0]], src };
        x.n++; by.set(src.sat, x);
      }
      for (const [sat, x] of by) {
        if ((f.b && sat !== f.b) || (f.m && !(sat === f.m + ':arc' || (sats[sat] && sats[sat].mod === f.m)))) continue;
        line(`sun|${b.id}|${sat}`, { d: S.toPath(S.route(x.src.p, b.pos, x.src.lane, 0, x.src.ring)), stroke: C(x.c || 'blue'),
          width: (1.1 + 0.5 * Math.min(x.n, 12)).toFixed(1), opacity: 0.45, cls: '' });
      }
    }
    for (const [k, p] of LINKS) if (p.dataset.gen !== String(gen)) { p.remove(); LINKS.delete(k); }
  }

  // ── The planets' frame, the gestures ────────────────────────────────────────────────────────────────────
  function frame(now) {
    raf = 0;
    if (!svg || !svg.isConnected) { last = null; return; }      // the view left: no frame until it is back
    const dt = last === null ? 0 : Math.min(0.1, (now - last) / 1000); last = now;
    const f = focusNow();
    let moving = grouped() && !f && !M.reduced;
    if (moving) tau += dt;
    for (const b of laid.bodies.filter(x => x.planets.length)) {
      const target = f && (f.s === b.id || (f.a && bodyOf.get(f.a) === b)) ? 1 : 0, g0 = grow.get(b.id) || 0;
      const g = M.reduced ? target : g0 + (target - g0) * Math.min(1, dt * 7), next = Math.abs(target - g) < 0.003 ? target : g;
      if (next !== g0) { grow.set(b.id, next); moving = true; }
    }
    if (moving) { place(); lines(); onPlace(); }
    if (now - heartAt >= 1000) { heartAt = now; heart(); }      // the watch's age, second by second
    raf = requestAnimationFrame(frame);
  }
  function focusOf(target) {
    const e = target && target.closest ? target : null; if (!e) return null;
    // SKY3 (#1246): read within the sky only. The page's <body> carries a data-m of its own (the phone's tab, « judge »):
    // read as a module, an empty spot of the sky took a focus on no module and dimmed everything (measured on Imladris).
    const up = sel => { const x = e.closest(sel); return x && svg && svg.contains(x) ? x : null; };
    const a = up('[data-a]'), s = up('[data-s]'), b = up('[data-b]'), m = up('[data-m]'), g = up('[data-g]');
    // GRD2: the badge opens the card of the one module its faults touch, else the centre's — that lists them.
    const mods = [...new Set((M && Array.isArray(M.faults) ? M.faults : []).flatMap(x => x.mods))];
    return a ? { a: a.dataset.a } : s ? { s: s.dataset.s } : b ? { b: b.dataset.b } : m ? { m: m.dataset.m }
      : g ? (mods.length === 1 ? { m: mods[0] } : { g: 1 }) : null;
  }
  const same = (x, y) => JSON.stringify(x || null) === JSON.stringify(y || null);
  // SKY11 (#1435, the relecture of Driver): a click (or Enter) on a sun whose group waits on something pins the group —
  // its bubble, its buttons —, as a click on its own body did; a calm group, the system's card. A hover, the system.
  // SKY13: a satellite whose NSG waits on something pins the NSG, as a sun does its group; a calm one, its card.
  function pinOf(f) {
    if (f && f.b && M) { const t = S.satSelf(M.tiles, f.b, k => S.satOf(k, sats)); return t && S.RANK(t.s || {}) ? { a: t.key } : f; }
    if (!f || !f.s || !laid) return f;
    const b = laid.bodies.find(x => x.id === f.s), t = b && b.self ? tileBy.get(b.self) : null;
    return t && S.RANK(t.s) ? { a: t.key } : f;
  }
  function set(h, p) {
    const before = focusNow(), pinned = pin;
    hover = h; pin = p;
    if (!same(before, focusNow())) { paint(); lines(); onFocus(focusNow()); }
    else if (!same(pinned, pin)) { faults(); onFocus(focusNow()); }   // SKY4: pinned or let go under the pointer — the card
                                                                        // follows the pin; GRD2: E′ follows it too
  }
  // SKY3 (#1246; Jonathan 26/11, on Imladris): a hover waits a moment before it dims the rest — the pointer that only
  // passes, entering the sky or going from one body to the next, lights nothing; leaving the sky is at once, the
  // keyboard and a click too.
  const HOVER_MS = 140;
  let hoverTimer = 0;
  function wantHover(h) {
    clearTimeout(hoverTimer);
    if (same(h, hover)) return;
    hoverTimer = setTimeout(() => set(h, pin), HOVER_MS);
  }
  // SKY16: the watch's words, said (a card of the watch), open its cards — the page's « The watch », given to the drawing
  // as heartOf is; never a pin.
  function watchOf(t) {
    const w = t && t.closest ? t.closest('[data-w]') : null;
    return !!w && !!svg && svg.contains(w) && !!w.textContent && !!M && typeof M.watchOpen === 'function';
  }
  function listen() {
    svg.addEventListener('mouseover', ev => wantHover(focusOf(ev.target)));
    svg.addEventListener('mouseleave', () => { clearTimeout(hoverTimer); set(null, pin); });
    svg.addEventListener('focusin', ev => set(focusOf(ev.target), pin));
    svg.addEventListener('click', ev => {
      if (watchOf(ev.target)) { M.watchOpen(); return; }
      const f = pinOf(focusOf(ev.target)); set(hover, same(f, pin) ? null : f);
    });
    // The keyboard pins as a click does: Enter or Space on what has the focus, again to let go.
    svg.addEventListener('keydown', ev => {
      if (ev.key !== 'Enter' && ev.key !== ' ') return;
      if (watchOf(ev.target)) { ev.preventDefault(); M.watchOpen(); return; }
      const f = pinOf(focusOf(ev.target)); if (!f) return;
      ev.preventDefault(); set(hover, same(f, pin) ? null : f);
    });
  }

  // SKY4: where a focus is drawn, and Glorfindel's disc, in the page's pixels — the floating card's place.
  function elOf(f) {
    if (!svg || !f) return null;
    const sunOf = k => { const b = bodyOf && bodyOf.get(k); return b && b.self === k ? (L.sun[b.id] || {}).g : null; };   // SKY11
    const satOf = k => { const t = tileBy.get(k), id = t && t.sat ? S.satOf(t.sat, sats) : '';                          // SKY13
                         return id ? [...svg.querySelectorAll('[data-b]')].find(g => g.dataset.b === id) : null; };
    return (f.a ? L.star[f.a] || sunOf(f.a) || satOf(f.a) : f.s ? (L.sun[f.s] || {}).g : f.m ? L.mod[f.m] : f.g ? L.core
      : f.b ? [...svg.querySelectorAll('[data-b]')].find(g => g.dataset.b === f.b) : null) || null;
  }
  function rectOf(f) { const e = elOf(f); return e ? e.getBoundingClientRect() : null; }
  // The relecture of SKY4: the card closed from within (its ✕, Escape), the keyboard's focus given back to what was
  // pinned — never dropped on the page's body.
  function focusOn(f) { const e = elOf(f); if (e && typeof e.focus === 'function') e.focus({ preventScroll: true }); }
  // SKY6: the svg fitted to its box (« meet »): the drawing where its matrix puts it, never at the box's top left.
  function centre() {
    const m = typeof svg.getScreenCTM === 'function' ? svg.getScreenCTM() : null;
    if (m && m.a) return { x: m.a * G.cx + m.e, y: m.d * G.cy + m.f, r: (G.RG + 46) * m.a };
    const r = svg.getBoundingClientRect(), k = r.width / G.W;
    return { x: r.left + G.cx * k, y: r.top + G.cy * k, r: (G.RG + 46) * k };
  }
  // SKY6: the sky fitted to its box — the drawing centred, or at its top in a tall box (the lists under it).
  // SKY7: and padY, its viewBox grown above and below (in its units) — the circle a little smaller in its box.
  function align(how, padY) {
    if (!svg) return;
    if (svg.getAttribute('preserveAspectRatio') !== `${how} meet`) svg.setAttribute('preserveAspectRatio', `${how} meet`);
    const p = Number(padY) > 0 ? Number(padY) : 0, vb = `0 ${-p} ${G.W} ${G.H + 2 * p}`;
    if (svg.getAttribute('viewBox') !== vb) svg.setAttribute('viewBox', vb);
    // SKY25: the page places its lists, then aligns the drawing (_skyLists) — where they are now, read again; when it
    // changed, the names and the sectors' words fitted to it, before the feed reads them (_skyFeedLines).
    if (!M || !laid) return;
    const k = keepNow();
    if (JSON.stringify(k) === JSON.stringify(KEEP)) return;
    KEEP = KEEPN = k;
    for (const sun of Object.values(L.sun || {})) { fit(sun.name); fit(sun.sub); }
    place(); rings(); keepClear();
  }
  // SKY6: a line of To judge or of the feed pins its tile, as a click on it in the sky would.
  function pinTo(f) { set(hover, f); }
  // SKY6: a planet's system (the bubble keeps beside it whole, never over its sun); a lone body, none.
  function systemOf(key) { const b = bodyOf && bodyOf.get(key); return b && b.planets && b.planets.length && L.sun && L.sun[b.id] ? b.id : null; }
  return { mount, focus: () => focusNow(), pinned: () => pin, unpin: () => set(hover, null), pinTo, align, systemOf, rectOf, centre, focusOn, _served: served };
})();
