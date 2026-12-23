// SKY1 (#1236; Jonathan 26/11, on a mockup): the map seen at 360° — Glorfindel at the centre, one node, its ring in
// three arcs (DETECT, PROTECT, RECOVER), their backends as satellites drawn from their arc (the workspaces, the
// NSGs, the vaults), and around them the estate. The systems follow « group by »: a sun per resource group (its
// VMs its planets), or per subscription, or one star per resource (« none », the constellation); Entra ID, the
// control plane, a group's own tile, lone bodies the size of a sun. A sector per subscription; out of reach,
// dashed. A line lights only when something happens on a tile; at rest, a hover draws the quiet ones.
//
// Pure — no page, no fetch, no clock of its own: what infra_sky_draw.js draws is decided here, and the suite runs
// it as it is (tests/unit/test_console_sky.py).
//
// A tile, as the page gives it: { key, name, own: 'identity'|'control_plane'|'resource_group'|'', sub, tenant, out,
//   law, nsg, vault, sat, s: { d, p, a, r } (infra_table.js's summary) }; `sat`, an NSG's own tile: the satellite it is
//   (SKY13).
// A lane (infra_groups.js): { key, label, own, out, tiles: [tiles] }.
const InfraSky = (() => {
  const G = { W: 1000, H: 920, cx: 500, cy: 460, RG: 72, RB: 172, RA: 372, RS: 336 };
  const ANG = { d: -Math.PI / 2, p: Math.PI / 6, r: 5 * Math.PI / 6 };
  const COLOR = { d: 'blue', p: 'orange', r: 'green' };
  const SAT_MAX = 6;                     // beyond, the smallest satellites of a module go into one « +N »
  const polar = (a, r) => [G.cx + Math.cos(a) * r, G.cy + Math.sin(a) * r];
  // SKY4 (#1249; Jonathan 26/11, on the mockup): the centre follows the estate — Glorfindel's ring and its satellites
  // larger for a small one, tighter for a large one, between 80 % and 140 %; 25 resources, the size it always had.
  const RG0 = G.RG, RB0 = G.RB;
  const scaleFor = n => Math.max(0.8, Math.min(1.4, 1 + (25 - (Number(n) || 0)) * 0.02));
  function size(n) {
    const f = scaleFor(n);
    // The satellites keep their gap from the ring (SKY5, Jonathan on Imladris: scaled with it, they went out to the orbit
    // of the systems and their words under the bodies there).
    G.RG = Math.round(RG0 * f); G.RB = G.RG + (RB0 - RG0);
    return f;
  }
  // SKY5 (#1257; Jonathan 27/11, on the mockup): the phone's sheet let go — at a fraction of the screen, at a speed in
  // px/ms (+ downward): its next rest, or 0, closed. Past a third of its lowest rest downward, or a quick swipe down,
  // closed; a quick swipe up, the top rest; else the nearest rest.
  function sheetRest(frac, speed, rests) {
    const low = rests[0], top = rests[rests.length - 1];
    if (speed > 0.9 || frac < low * 2 / 3) return 0;
    if (speed < -0.9) return top;
    return rests.reduce((a, r) => (Math.abs(r - frac) < Math.abs(a - frac) ? r : a), low);
  }
  const SHEET_RESTS = [0.55, 0.92];      // SKY5: half the screen, then nearly all of it
  // SKY4: where the floating card goes, in its frame's own pixels. Places around what was clicked — beside it, above,
  // below, at its corners — and the frame's four corners, each held inside the frame; the best is the one that keeps
  // off Glorfindel's disc first (by how far it would go into it), then off what was clicked, then the nearest to it.
  // box: { w, h }; t: { x, y, w, h } (what was clicked); card: { w, h }; c: { x, y, r } (the centre's disc, at its
  // scale: InfraSky.size); view: { y0, y1 }, the window's band in the frame — the card held within it (the frame may be
  // taller than the window). Nowhere off the disc (a narrow frame, a small estate's larger centre), or a card wider
  // than the frame: null — under the circle, as on a phone (the relecture of SKY4).
  // SKY6: avoid, the lists in the sky ({ x, y, w, h } each) — a place over one weighs less than over what was clicked.
  function placeCard(box, t, card, c, view, avoid) {
    const pad = 8, gap = 14, w = card.w, h = card.h, tx = t.x + t.w / 2, ty = t.y + t.h / 2;
    const top0 = Math.max(pad, (view ? view.y0 : 0) + pad), top1 = Math.max(top0, Math.min(box.h, view ? view.y1 : box.h) - h - pad);
    const hold = ([x, y]) => [Math.max(pad, Math.min(box.w - w - pad, x)), Math.max(top0, Math.min(top1, y))];
    const R = t.x + t.w + gap, L = t.x - w - gap, B = t.y + t.h + gap, A = t.y - h - gap;
    // SKY7: under and above each list too — the circle at the right, the room left in the left column between them.
    const byLists = (avoid || []).flatMap(o => [[o.x, o.y + o.h + gap], [o.x, o.y - h - gap]]);
    const places = [[R, ty - h / 2], [L, ty - h / 2], [tx - w / 2, B], [tx - w / 2, A], [R, B], [L, B], [R, A], [L, A],
                    [pad, top0], [box.w - w - pad, top0], [pad, top1], [box.w - w - pad, top1], ...byLists].map(hold);
    const into = ([x, y]) => Math.max(0, c.r - Math.hypot(Math.max(x, Math.min(c.x, x + w)) - c.x, Math.max(y, Math.min(c.y, y + h)) - c.y));
    const covers = ([x, y]) => x < t.x + t.w && x + w > t.x && y < t.y + t.h && y + h > t.y;
    const far = ([x, y]) => Math.hypot(Math.max(x - tx, 0, tx - x - w), Math.max(y - ty, 0, ty - y - h));
    const over = ([x, y]) => (avoid || []).filter(o => x < o.x + o.w && x + w > o.x && y < o.y + o.h && y + h > o.y).length;
    const score = p => into(p) * 1e5 + (covers(p) ? 1e4 : 0) + over(p) * 5e3 + far(p);
    const best = places.reduce((b, p) => (score(p) < score(b) ? p : b));
    if (into(best) > 0 || w > box.w - 2 * pad) return null;
    return { left: Math.round(best[0]), top: Math.round(best[1]) };
  }

  // SKY6 (#1268; Jonathan 27/11, on the mockup): the lists in the sky — To judge, the feed, the legend, GUARDRAILS — in
  // the room the circle leaves in its box, the sky fitted to the window (width and height, as the svg's « meet » draws
  // it). A box with a column beside the circle (« sides »): the feed at the top left, To judge at the top right, at the
  // edges; the legend at the bottom left, as wide as the circle lets it. A tall one (« below »): the circle at the top,
  // the three under it. Else (« left », SKY7; « corners » until then): the circle at the right, the three at the left,
  // To judge at the top. Never into the orbit's labels (RL). No band any more (GRD1, GRD2: said in GUARDRAILS and at the
  // centre).
  // box: { w, h }; heightOf(name, width): a list's height at a width, as the page measures it. Rects in the box's px:
  // { left|right, top|bottom, width, maxH }.
  const RL = 458;                                  // the orbit's outermost labels, from the centre
  // SKY7 (#1282): the arc the sky draws around its sectors, from the centre, as infra_sky_draw.js draws it. SKY8 (#1288;
  // Jonathan 27/11): one arc in the three views — « none » drew it a little wider (the orbit's RA + 56, 428), the circle
  // a size larger than in the grouped views; now at the satellites' ring + 88 in all three.
  const arcR = () => G.RS + 88;
  const LINE_GAP = 8;                              // a line of the feed, off the arc
  const LEFT_COL = 420, SHRINK_MAX = 0.1;          // SKY7: a line of the feed whole at the circle's widest; the circle at most 10 % smaller
  const EDGE = 16, COL = 440, SIDE_MIN = 300, TALL_MIN = 220;
  function skyFit(box) {
    const k = Math.min(box.w / G.W, box.h / G.H), side = (box.w - G.W * k) / 2, below = box.h - G.H * k;
    const tall = side < SIDE_MIN && below >= TALL_MIN;
    return { k, side, below, tall, c: { x: box.w / 2, y: tall ? G.cy * k : box.h / 2, r: RL * k } };
  }
  // SKY15 (Jonathan 07/12, on a 34" screen, then on the mockup): beside the circle, the four lists' text grown as the
  // room there grows past COL — one factor (the page sets it as their CSS zoom), ×1.5 at most, which follows the
  // browser's window, never the screen; their columns as wide as their text grows. 1 under COL, and everywhere else.
  // SKY22 (Jonathan 16/12, on the 34″: « to judge et live feed écrits trop gros », « ça fait tache comparé aux noms
  // dans la constellation »): never past the circle's own scale (k) — the lists' text grows as the names drawn in the
  // circle do, never more. On the 34″ (its box 3400 × 1158), ×1.26, no longer ×1.5 beside names at ×1.26.
  const ZOOM_MAX = 1.5;
  function listZoom(box) {
    const f = skyFit(box);
    if (!(f.side >= SIDE_MIN)) return 1;
    return Math.round(Math.max(1, Math.min(ZOOM_MAX, f.k, Math.floor(f.side - 40) / COL)) * 100) / 100;
  }
  function skyLists(box, heightOf, feed) {
    const f = skyFit(box), c = f.c;
    // A corner's list as wide as it may be, as tall as it may be (maxH: past it, its content scrolls), its height read at
    // that width, its inner corner kept off the circle. A list that reaches the centre's height has the whole radius to
    // keep off (the relecture: a sqrt of a negative, NaN, a feed of 52 lines over the drawing and the legend); still
    // into it at its least width, shorter — its content scrolls.
    const corner = (name, top, wide, edge, least, maxH) => {
      const tall = maxH || Infinity;
      const room = (w, h) => {
        const dy = top ? c.y - (edge + h) : (box.h - edge - h) - c.y;
        const dx = dy >= c.r ? 0 : dy <= 0 ? c.r : Math.sqrt(c.r * c.r - dy * dy);
        return Math.max(least, Math.floor(c.x - edge - dx - 8));
      };
      let w = wide, h = Math.min(heightOf(name, w), tall);
      for (let i = 0; i < 4; i++) {
        const r = room(w, h);
        if (w <= r) break;
        w = r; h = Math.min(heightOf(name, w), tall);
      }
      const a = Math.max(0, c.x - edge - w - 8);
      const fit = a >= c.r ? Infinity : Math.floor((top ? c.y - edge : box.h - edge - c.y) - Math.sqrt(c.r * c.r - a * a));
      const cap = Math.max(40, Math.min(tall, fit));
      return { w, h: Math.min(h, cap), maxH: Number.isFinite(cap) ? cap : null };
    };
    // SKY7: a list at the left from a top under another's: as wide as it may be, its nearest point kept off the circle.
    const column = (name, top, wide, least, maxH) => {
      const room = h => {
        const dy = top + h < c.y ? c.y - (top + h) : top > c.y ? top - c.y : 0, dx = dy >= c.r ? 0 : Math.sqrt(c.r * c.r - dy * dy);
        return Math.max(least, Math.floor(c.x - 10 - dx - 8));
      };
      let w = wide, h = Math.min(heightOf(name, w), maxH);
      for (let i = 0; i < 4; i++) {
        const r = room(h);
        if (w <= r) break;
        w = r; h = Math.min(heightOf(name, w), maxH);
      }
      return { w, h };
    };
    const out = { arr: '', align: f.tall ? 'xMidYMin' : 'xMidYMid', c, zoom: 1 };
    if (f.side >= SIDE_MIN) {
      // SKY15: each width at the lists' zoom (listZoom) — the room beside the circle still their bound.
      const z = listZoom(box);
      const ww = Math.min(Math.round(COL * z), Math.floor(f.side - 40));
      const lg = corner('legend', false, Math.min(Math.round(1100 * z), box.w - 2 * EDGE), 14, ww);
      out.zoom = z;
      out.arr = 'sides';
      out.legend = { left: EDGE, bottom: 14, width: lg.w, maxH: lg.maxH };
      out.feed = { left: EDGE, top: EDGE, width: ww, maxH: Math.max(120, Math.floor(box.h - 14 - lg.h - 3 * EDGE)) };
      // SKY14 (#1815; Jonathan 07/12, on a 34" screen: To judge scrolled, the room under it empty): To judge down to
      // GUARDRAILS — GUARDRAILS' own height read first, To judge the rest of the column; never under 45 % of the box.
      const gNat = corner('guard', false, ww, 14, Math.min(ww, 200)).h;
      out.judge = { right: EDGE, top: EDGE, width: ww, maxH: Math.max(Math.floor(box.h * 0.45), Math.floor(box.h - EDGE - gNat - 14 - 2 * EDGE)) };
      // GRD1 (#1364; Jonathan 30/11): GUARDRAILS in the corner the three leave, at the bottom right, under To judge as
      // tall as To judge lets it — its inner corner kept off the circle, as the legend's.
      const jh = Math.min(heightOf('judge', ww), out.judge.maxH);
      const gd = corner('guard', false, ww, 14, Math.min(ww, 200), Math.max(60, Math.floor(box.h - EDGE - jh - 14 - 2 * EDGE)));
      out.guard = { right: EDGE, bottom: 14, width: gd.w, maxH: gd.maxH };
    } else if (f.tall) {
      // Under the circle: the legend across, then the feed at the left and To judge at the right — the same order.
      const top = Math.round(G.H * f.k + 4), lw = Math.max(0, box.w - 24), lh = heightOf('legend', lw);
      const half = Math.max(0, Math.floor((box.w - 36) / 2)), y = top + lh + 10, room = Math.max(120, Math.floor(box.h - y - 12));
      out.arr = 'below';
      out.legend = { left: 12, top, width: lw };
      out.feed = { left: 12, top: y, width: half, maxH: room };
      // GRD1: To judge, then GUARDRAILS under it, at the right — each its share of the height left.
      const jmax = Math.max(60, Math.floor(room * 0.55)), jh = Math.min(heightOf('judge', half), jmax);
      out.judge = { right: 12, top: y, width: half, maxH: jmax };
      out.guard = { right: 12, top: y + jh + 10, width: half, maxH: Math.max(60, Math.floor(box.h - (y + jh + 10) - 12)) };
    } else {
      // SKY7 (#1282; Jonathan 27/11, « Cercle à droite », « To judge, puis le fil »): too little room beside a centred
      // circle (its corners before) — the circle set at the right (xMaxYMid), the room of both sides given to the left,
      // the three there: To judge at the top, the feed under it, the legend at the bottom, each as wide as the circle
      // lets it where it is.
      // Jonathan (27/11): the circle a little smaller if need be, the most lines seen — down to SHRINK_MAX, as small as
      // a line of LEFT_COL px stays whole beside its widest (its arc, or its outermost labels without it). The drawing
      // follows (padY: its viewBox grown above and below, InfraSkyDraw.align).
      const arcG = feed && Number.isFinite(feed.arc) ? feed.arc : RL;
      f.k = Math.max(f.k * (1 - SHRINK_MAX), Math.min(f.k, (box.w - 10 - LEFT_COL - LINE_GAP) / (G.W - G.cx + arcG)));
      c.x = box.w - (G.W - G.cx) * f.k; c.r = RL * f.k;
      out.padY = Math.max(0, Math.round((box.h / f.k - G.H) / 2 * 10) / 10);
      // SKY24 (Jonathan 21/12, « une barre de slide horizontale sur la colonne to judge … alors qu'on a la place »): To
      // judge as wide as in the sides (COL), the circle permitting — no longer 300 px, where a card's head (EXERCISE,
      // DETECT ONLY, its time: JUG8, WHO3, WHO5) no longer held: its time out of the list, its title at 0.
      const lg = corner('legend', false, 430, 10, 200, Math.floor(box.h / 3)), jd = corner('judge', true, COL, 10, 200, Math.floor(box.h * 0.45));
      // GRD1 (#1364): GUARDRAILS above the legend, at the bottom left — measured: between To judge and the feed, it
      // pushed the feed down to the circle's widest, where its lines lost their time, their action, their share (370 px
      // of a line kept, 400 needed); its own lines wrap. As tall as 22 % of the box at most: the feed keeps the most.
      const top = 10 + jd.h + 14, gmax = Math.floor(box.h * 0.22);
      let gtop = box.h - 10 - lg.h - 14 - Math.min(heightOf('guard', 330), gmax);
      const gd = column('guard', gtop, 330, 200, gmax);
      gtop = box.h - 10 - lg.h - 14 - gd.h;
      const fd = column('feed', top, 330, 200, Math.max(60, gtop - 14 - top));
      out.arr = 'left'; out.align = 'xMaxYMid';
      out.judge = { left: 10, top: 10, width: jd.w, maxH: jd.maxH };
      out.guard = { left: 10, top: gtop, width: gd.w, maxH: gmax };
      out.feed = { left: 10, top, width: fd.w, maxH: Math.max(60, gtop - 14 - top) };
      out.legend = { left: 10, bottom: 10, width: lg.w, maxH: lg.maxH };
    }
    // SKY7 (#1282; Jonathan 27/11, « Jusqu'à l'anneau »): beside the circle or in its corner, the feed as wide as its
    // widest line (feed.natural, as the page measures it), short of To judge — no longer a fixed width nor its corner
    // kept off the orbit's outermost labels (RL) for the whole list: each line is kept off the arc at its own height,
    // and off the labels drawn there (lineRight; feed.arc, the arc's radius). Never narrower than before; its height as
    // at first; its height to where a line keeps its time, its action and its share. Under the circle: as before.
    if (feed && out.arr !== 'below') {
      if (Number.isFinite(feed.natural)) {
        const room = out.arr === 'left' ? c.x - out.feed.left                            // short of the circle's centre
          : box.w - out.feed.left - out.judge.right - out.judge.width - 40;               // short of To judge, 40 px off it
        out.feed.width = Math.max(out.feed.width, Math.min(Math.ceil(feed.natural), Math.floor(room)));
      }
      if (Number.isFinite(feed.arc)) {
        out.feed.arc = feed.arc * f.k;
        // As tall as the arc leaves each line its time, its action and its share (feed.least, from the list's left):
        // past that depth, it scrolls — a line never cut in its digits, only its name.
        const r = out.feed.arc + LINE_GAP, a = c.x - out.feed.left - feed.least;
        if (Number.isFinite(feed.least) && a < r) {
          const deep = Math.floor(c.y - Math.sqrt(r * r - Math.max(0, a) * Math.max(0, a)) - out.feed.top);
          out.feed.maxH = Math.max(60, Math.min(out.feed.maxH || Infinity, deep));
        }
      }
    }
    return out;
  }
  // SKY6: the bubble beside what it is on — its outer side first (away from the centre), then its inner side, below it,
  // above it: the first clear of the lists and off its target, held within the box. As tall as it is, else shorter, down
  // to its least (its content scrolls): the tallest that finds such a place (the second relecture: a bubble of verdicts,
  // tall, held at the top of the box, laid over To judge or the feed). No place even then: clear false — a bubble that
  // opens by itself does not, a clicked one takes the first place off its target. t: { x, y, w, h } (what it is on, its
  // system's bounds for a planet); size: { w, h } (the height its content wants); c: the centre; lists: [{ x, y, w, h }].
  // Returns { left, top, h, clear }.
  function bubbleAt(box, t, size, c, lists, least) {
    const pad = 8, gap = 16, w = size.w, tx = t.x + t.w / 2, ty = t.y + t.h / 2, right = tx >= c.x;
    const out = right ? t.x + t.w + gap : t.x - w - gap, inn = right ? t.x - w - gap : t.x + t.w + gap;
    const at = h => [[out, ty - h / 2], [inn, ty - h / 2], [tx - w / 2, t.y + t.h + 12], [tx - w / 2, t.y - h - 12]]
      .map(([x, y]) => [Math.max(pad, Math.min(box.w - w - pad, x)), Math.max(pad, Math.min(box.h - h - pad, y))]);
    // SKY11 (#1435): never over Glorfindel's disc (`c.r`, its labels with it), as the card (placeCard) — its inner side,
    // toward the centre, a place only when it keeps off it. `into`: how far it reaches into the disc.
    const into = ([x, y], h) => (c.r ? Math.max(0, c.r - Math.hypot(Math.max(x, Math.min(c.x, x + w)) - c.x, Math.max(y, Math.min(c.y, y + h)) - c.y)) : 0);
    const disc = (p, h) => into(p, h) > 0;
    const off = ([x, y], h) => (lists || []).every(o => x >= o.x + o.w || x + w <= o.x || y >= o.y + o.h || y + h <= o.y);
    const clear = (p, h) => !disc(p, h) && off(p, h);
    // Held within the box, a place may come back over its own target (the relecture: a tall window): never then.
    const covers = ([x, y], h) => x < t.x + t.w && x + w > t.x && y < t.y + t.h && y + h > t.y;
    const lo = Math.min(size.h, least || 140);
    for (let h = size.h; ; h = Math.max(lo, h - 20)) {
      const q = at(h).find(p => clear(p, h) && !covers(p, h));
      if (q) return { left: Math.round(q[0]), top: Math.round(q[1]), h: Math.round(h), clear: true };
      if (h === lo) break;
    }
    // No place off both (a system alone at the sky's top, measured at 1 600 × 900): off the lists still — the relecture of
    // SKY6, twice —, the least over the disc.
    let best = null;
    for (let h = size.h; ; h = Math.max(lo, h - 20)) {
      for (const p of at(h)) if (off(p, h) && !covers(p, h) && (!best || into(p, h) < best.i)) best = { p, h, i: into(p, h) };
      if (h === lo) break;
    }
    if (best) return { left: Math.round(best.p[0]), top: Math.round(best.p[1]), h: Math.round(best.h), clear: true };
    const tries = at(size.h), q = tries.find(p => !covers(p, size.h) && !disc(p, size.h)) || tries.find(p => !covers(p, size.h)) || tries[0];
    return { left: Math.round(q[0]), top: Math.round(q[1]), h: Math.round(size.h), clear: false };
  }
  // SKY6: a bubble that opens by itself stays a minute (an event that leaves a card to judge or to approve).
  const BUBBLE_MS = 60000;

  // The bodies: a system per lane (its tiles that orbit: a VM, a cluster, an NSG no satellite is — SKY13), a lone body
  // per tile of its own (Entra ID, the control plane, a group) — and, without a grouping, a lone star per tile.
  // SKY11 (#1435; Jonathan 01/12, on a mockup): grouped by resource group, the group's own tile — a card filed on the
  // group — is its sun, never a second body beside it; without VMs, or grouped otherwise, it keeps its own body.
  function selfOf(lane, mode) {
    return mode === 'rg' && lane.tiles.some(t => !t.own && !t.sat) ? lane.tiles.find(t => t.own === 'resource_group') || null : null;
  }
  // SKY13 (#1483; Jonathan 02/12, on a mockup): an NSG's own tile — a card filed on the NSG — is its satellite of PROTECT,
  // never a second body in the sky, in every view; the page names it (`sat`: an NSG of the inventory that governs a VM,
  // in reach), one it does not know keeps its body. What a satellite says of its own: the tile among those it is that
  // asks the most (a « +N » holds several), else none.
  function satSelf(tiles, id, satOfId) {
    let best = null;
    for (const t of tiles || []) if (t.sat && satOfId(t.sat) === id && (!best || RANK(t.s || {}) > RANK(best.s || {}))) best = t;
    return best;
  }
  // SKY11: what waits on tiles, in words — the sun's line and the system's card say the same (the relecture: a card
  // other than a verdict, purple, was left out).
  const SAID = [[s => s.p === 'isolated' || s.p === 'both', 'isolated'], [s => s.p === 'blocked' || s.p === 'both', 'blocked'],
                [s => s.a, 'to approve'], [s => s.d === 'judge', 'to judge'], [s => s.d === 'card', 'with a card'],
                [s => s.r === 'restoring', 'restoring']];
  const said = ts => SAID.map(([w, word]) => [ts.filter(t => w(t.s || {})).length, word]).filter(([n]) => n).map(([n, word]) => `${n} ${word}`);
  function bodies(tiles, lanes, mode) {
    const out = [];
    const sectorOf = t => (t.tenant ? 'tenant' : t.sub || '?');
    if (mode === 'none' || !lanes) {
      // SKY8: a tile of its own (Entra ID, the control plane) the size it is in a grouped view, and its share as there.
      for (const t of tiles.filter(x => !x.sat)) out.push({ id: 'star:' + t.key, lone: t.key, planets: [], sector: sectorOf(t), out: !!t.out, w: t.own ? 1.5 : 1 });
      return out;
    }
    for (const l of lanes) {
      const orbit = l.tiles.filter(t => !t.own && !t.sat);
      const self = selfOf(l, mode);
      for (const t of l.tiles.filter(t => t.own && t !== self)) out.push({ id: 'lone:' + t.key, lone: t.key, planets: [], sector: sectorOf(t), out: !!t.out, w: 1.5 });
      if (orbit.length) out.push({ id: 'sys:' + l.key, label: l.label, lone: null, planets: orbit.map(t => t.key), self: self ? self.key : null,
                                   sector: sectorOf(orbit[0]), out: !!l.out, own: !!l.own, w: 1 + orbit.length * 0.35 });
    }
    return out;
  }

  // Their place: a sector per subscription (the tenant's at the top, then the order given), each body a share of
  // the circle by its weight; a sun's size and its planets' orbit by how many it holds.
  // SKY25: `sides`, a sector's side of the tenant's ({ <key>: 1 | -1 }, reachSides) — 1 just after it (at its right,
  // the circle runs clockwise), -1 at the end (just before it, at its left); the others between, in their order.
  function layout(list, gap = 0.16, sides = null) {
    const sectors = [];
    for (const b of list) if (!sectors.some(s => s.key === b.sector)) sectors.push({ key: b.sector, out: b.out });
    const side = s => (s.key === 'tenant' ? -2 : (sides && sides[s.key]) === 1 ? -1 : (sides && sides[s.key]) === -1 ? 1 : 0);
    sectors.sort((x, y) => side(x) - side(y));
    const total = list.reduce((n, b) => n + b.w, 0) || 1, span = 2 * Math.PI - gap * sectors.length;
    const first = list.filter(b => b.sector === sectors[0]?.key).reduce((n, b) => n + b.w, 0);
    let a = -Math.PI / 2 - (span * first / total) / 2;
    const placed = [];
    for (const s of sectors) {
      s.a0 = a;
      for (const b of list.filter(x => x.sector === s.key)) {
        const w = span * b.w / total, n = b.planets.length;
        placed.push({ ...b, ang: a + w / 2, pos: polar(a + w / 2, n ? G.RS : (list.every(x => !x.planets.length) ? G.RA : G.RS)),
                      rs: 7 + n * 0.75, pr: n ? 28 + n * 3.8 : 0 });
        a += w;
      }
      s.a1 = a; a += gap;
    }
    return { bodies: placed, sectors };
  }

  // A planet's place on its orbit: k of n, turned by tau (seconds) at one turn in 90 s.
  const OMEGA = 2 * Math.PI / 90;
  function planetAt(body, k, tau) {
    const phi = 2 * Math.PI * k / Math.max(1, body.planets.length) + OMEGA * tau + body.ang;
    return [body.pos[0] + Math.cos(phi) * body.pr, body.pos[1] + Math.sin(phi) * body.pr];
  }

  // The satellites of a module, spread around its arc; beyond SAT_MAX, the smallest ones into one « +N ».
  function satellites(list, served) {
    const sized = list.map(b => ({ ...b, n: served(b.id) })).sort((x, y) => y.n - x.n);
    const kept = sized.length > SAT_MAX ? sized.slice(0, SAT_MAX - 1) : sized;
    if (sized.length > SAT_MAX) {
      const rest = sized.slice(SAT_MAX - 1);
      kept.push({ id: 'more:' + rest.map(b => b.id).join('|'), name: `+${rest.length}`, more: rest.map(b => b.id), n: rest.reduce((x, b) => x + b.n, 0) });
    }
    return kept;
  }
  // SKY20 (Jonathan 08/12, on the sky: « c'est marrant, les fils sont croisés »): a module's satellites side by side in
  // the order of where what each serves stands, seen from its arc — the one whose tiles lie on the left, on the left.
  // By size, the watch's workspace, which serves nearly all, went on the left and a directory's own (SKY12) on the
  // right, over their tiles of Entra ID the other way round: their lines crossed. Size still chooses who goes into the
  // « +N » (satellites). Where a satellite's tiles stand: the mean of their bodies' angles (`bodyOf`, the draw's), from
  // its module's; two at one place, their order as given.
  // SKY22 (Jonathan 16/12, on the sky: the workspace on the left, its lines over the directory to its VMs at the bottom
  // right): those that serve no body together at one end of the arc, on the side the others' lines leave free — at the
  // start when more of their lines go to the right (each tile served, where it stands, never its satellite's mean), at
  // the end otherwise (as before: when more go to the left, as many each way, or none serves one). At the end always, a
  // directory that served nothing (« 0 watched ») pushed the workspace to the left, away from all it serves: its lines
  // crossed the directory.
  // A tile's side, seen from its arc: the sign of the sine of its angle from it — right +1, left -1, straight ahead 0.
  const FIELD = { d: 'law', p: 'nsg', r: 'vault' };
  function facing(mods, tiles, bodyOf) {
    const out = {};
    for (const [m, list] of Object.entries(mods)) {
      const side = b => {
        const ids = b.more || [b.id];
        const as = tiles.filter(t => ids.includes(t[FIELD[m]])).map(t => bodyOf.get(t.key)).filter(Boolean).map(x => x.ang);
        if (!as.length) return { d: NaN, lean: 0 };
        let d = Math.atan2(as.reduce((n, a) => n + Math.sin(a), 0), as.reduce((n, a) => n + Math.cos(a), 0)) - ANG[m];
        while (d > Math.PI) d -= 2 * Math.PI;
        while (d <= -Math.PI) d += 2 * Math.PI;
        return { d, lean: as.reduce((n, a) => n + Math.sign(Math.sin(a - ANG[m])), 0) };
      };
      const ds = list.map((b, i) => ({ b, i, ...side(b) }));
      const lean = ds.reduce((n, x) => n + x.lean, 0);
      for (const x of ds) if (Number.isNaN(x.d)) x.d = lean > 0 ? -Infinity : Infinity;
      out[m] = ds.sort((x, y) => (x.d === y.d ? 0 : x.d - y.d) || x.i - y.i).map(x => x.b);
    }
    return out;
  }
  // SKY25 (#2189; Jonathan 23/12, on Imladris: the line of a group out of reach up to the frame's edge, its sector at
  // the left, the workspace that watches it at the right): a sector out of reach beside the tenant's, on the side its
  // workspaces stand on DETECT's arc (`dSats`, facing's, left to right) — it has DETECT's lines only. Each of its tiles
  // counts its workspace's side (its place from the arc's middle); more at the right, just after the tenant (1), else
  // at the end (-1): the room it took at the left, as before. A tile with no workspace counts for none.
  function reachSides(sectors, dSats, tiles) {
    const out = {}, n = (dSats || []).length;
    const sideOf = id => {
      const j = (dSats || []).findIndex(b => b.id === id || (b.more || []).includes(id));
      return j < 0 ? 0 : Math.sign(j - (n - 1) / 2);
    };
    const keyOf = t => (t.tenant ? 'tenant' : t.sub || '?');
    for (const s of sectors || []) {
      if (!s.out || s.key === 'tenant') continue;
      const lean = (tiles || []).filter(t => keyOf(t) === s.key && t.law).reduce((a, t) => a + sideOf(t.law), 0);
      out[s.key] = lean > 0 ? 1 : -1;
    }
    return out;
  }
  function placeSatellites(mods) {
    const pos = {};
    for (const [m, list] of Object.entries(mods)) list.forEach((b, j) => {
      pos[b.id] = { ...b, mod: m, at: polar(ANG[m] + (j - (list.length - 1) / 2) * 0.36, G.RB), r: 7 + Math.sqrt(b.n || 0) * 1.6 };
    });
    return pos;
  }
  // The satellite a backend is drawn as: itself, or the « +N » that holds it.
  function satOf(id, sats) {
    if (sats[id]) return id;
    const m = Object.keys(sats).find(k => (sats[k].more || []).includes(id));
    return m || '';
  }

  // What lights the lines of a tile: the backend that acts, its colour, flowing (a human must act) or pulsing (a
  // restore). `all`: its quiet lines too (a hover). Out of reach: DETECT's only. A tile's NSG unknown: from the
  // PROTECT arc itself.
  // LEG2 (#1244; Jonathan 26/11): a card waiting for a human in its action's colour, as the legend says it (LEG1),
  // dotted and flowing, from the backend that acts — a detection from its workspace, an isolation or a block from its
  // NSG, a restore from its vault, another card from PROTECT. `s.w`: what waits, by kind (the page's _waitKind).
  const WAIT = { detect: ['law', 'blue'], isolate: ['nsg', 'red'], block: ['nsg', 'orange'], restore: ['vault', 'green'],
                 other: ['nsg', 'purple'] };
  function linesOf(t, all) {
    const s = t.s || {}, out = [];
    const from = { law: t.law || 'd:arc', nsg: t.nsg || 'p:arc', vault: t.vault || 'r:arc' };
    const waits = (Array.isArray(s.w) ? s.w : []).filter(k => Object.hasOwn(WAIT, k) && (!t.out || k === 'detect'));
    const waitsFrom = m => waits.some(k => WAIT[k][0] === m);
    for (const k of waits) out.push({ from: from[WAIT[k][0]], c: WAIT[k][1], wait: true });
    if (all && s.d && !waitsFrom('law')) out.push({ from: from.law, c: 'blue', faint: true });
    if (!t.out && s.p) {
      if (s.p === 'isolated' || s.p === 'both') out.push({ from: from.nsg, c: 'red' });
      if (s.p === 'blocked' || s.p === 'both') out.push({ from: from.nsg, c: 'orange' });
      if (all && s.p === 'ready' && !waitsFrom('nsg')) out.push({ from: from.nsg, c: 'orange', faint: true });
    }
    if (!t.out && s.r === 'restoring') out.push({ from: from.vault, c: 'green', pulse: true });
    else if (all && !t.out && s.r === 'protected' && !waitsFrom('vault')) out.push({ from: from.vault, c: 'green', faint: true });
    return out;
  }
  // What asks for the eye on a tile, and its weight: the worst on a system colours its sun.
  const RANK = s => (s.p === 'isolated' || s.p === 'both' ? 5 : s.p === 'blocked' ? 4 : s.r === 'restoring' ? 3
    : s.a || s.d === 'judge' || s.d === 'card' ? 2 : 0);
  // LEG2: a tile on which only verdicts wait (detections, a rule proposed) is blue — the legend's « a verdict waits ».
  const verdict = s => Array.isArray(s.w) && s.w.length > 0 && s.w.every(k => k === 'detect');
  const TONE = s => (RANK(s) === 2 && verdict(s) ? 'verdict' : ['quiet', '', 'wait', 'green', 'orange', 'red'][RANK(s)] || 'quiet');

  // A line never crosses Glorfindel. SKY11 (#1435; Jonathan 01/12, « les traits jaunes font un effet un poil bizarre »):
  // one arc — it turns and moves out or in at once, from its satellite to its target, never nearer the centre than its two
  // ends (never across Glorfindel); its lane a bulge at its middle, so that two satellites' lines never share a track.
  // Before, it went out to its lane first, nearly without turning, ran around, then came in: an S. A near target, one
  // smooth curve.
  const smooth = x => x * x * (3 - 2 * x);
  const quad = (p, q, r, n = 20) => Array.from({ length: n + 1 }, (_, i) => {
    const u = i / n, v = 1 - u;
    return [v * v * p[0] + 2 * v * u * q[0] + u * u * r[0], v * v * p[1] + 2 * v * u * q[1] + u * u * r[1]];
  });
  function route(p1, p2, lane, shift = 0, ring = false) {
    const { cx, cy } = G;
    const a1 = Math.atan2(p1[1] - cy, p1[0] - cx), r1 = Math.hypot(p1[0] - cx, p1[1] - cy);
    const a2 = Math.atan2(p2[1] - cy, p2[0] - cx), r2 = Math.hypot(p2[0] - cx, p2[1] - cy);
    let da = a2 - a1; while (da > Math.PI) da -= 2 * Math.PI; while (da < -Math.PI) da += 2 * Math.PI;
    if (Math.abs(da) < 0.6) {
      const mx = (p1[0] + p2[0]) / 2, my = (p1[1] + p2[1]) / 2, dx = p2[0] - p1[0], dy = p2[1] - p1[1], len = Math.hypot(dx, dy) || 1;
      const ox = mx - cx, oy = my - cy, ol = Math.hypot(ox, oy) || 1;
      return quad(p1, [mx - dy / len * shift * 2.5 + ox / ol * 10, my + dx / len * shift * 2.5 + oy / ol * 10], p2, 24);
    }
    // Its lane a bulge (as on the mockup Jonathan validated: 14, 3 a lane, its colour's step), never inward. From the
    // ring itself (`ring`: a tile with no satellite of its module, said by its source — never read from a radius, which
    // a satellite's rounding puts under its own), out first, then the arc: never along Glorfindel's names.
    const bulge = (lane - (lane >= LANE0.none ? LANE0.none : LANE0.grouped)) * 0.6 + shift + 14, wait = ring ? 0.2 : 0, pts = [];
    for (let i = 0; i <= 48; i++) {
      const t = i / 48, s = smooth(t);
      pts.push(polar(a1 + da * smooth(Math.max(0, (t - wait) / (1 - wait))), r1 + (r2 - r1) * s + Math.max(0, bulge) * Math.sin(Math.PI * t)));
    }
    return pts;
  }
  // Into a system: toward the planet itself when it faces the source, toward the sun when it hides behind it, then
  // from the system's edge in one arc to the planet — no elbow, no jump as it turns.
  function intoSystem(src, sun, pr, to, lane, shift, ring = false) {
    const px = to[0] - sun[0], py = to[1] - sun[1], sx = src[0] - sun[0], sy = src[1] - sun[1];
    const k = ((px * sx + py * sy) / ((Math.hypot(px, py) * Math.hypot(sx, sy)) || 1) + 1) / 2;
    const w = [sun[0] + px * k, sun[1] + py * k], pts = route(src, w, lane, shift, ring);
    let i = pts.findIndex(q => Math.hypot(q[0] - sun[0], q[1] - sun[1]) < pr * 1.1);
    if (i < 1) i = pts.length - 1;
    return pts.slice(0, i).concat(quad(pts[i], w, to, 14));
  }
  // Each satellite its own lane; two colours never on one track.
  // LEG2 (its relecture): a line waiting of the colour of a line done — an isolation and its check that failed — runs
  // a step beside it, never under it.
  const SHIFT = { red: 0, orange: 5, purple: -5, green: 3, blue: -3, wait: 8 };
  const LANE0 = { grouped: G.RB + 32, none: 268 };   // where a satellite's lanes start: grouped, or not
  function laneOf(index, grouped) { return (grouped ? LANE0.grouped : LANE0.none) + (index % 9) * 5; }
  const toPath = pts => 'M' + pts.map(q => q[0].toFixed(1) + ',' + q[1].toFixed(1)).join(' L');

  // What a focus serves — the tiles a hover lights: a tile, a system's planets, what a satellite serves, a module's
  // reach. Out of reach, PROTECT and RECOVER serve nothing (the watch acts only in its own subscription).
  function served(f, tiles, list, satOfId) {
    if (!f) return null;
    if (f.a) return new Set([f.a]);
    if (f.s) { const b = list.find(x => x.id === f.s); return new Set(b ? (b.lone ? [b.lone] : [...b.planets, ...(b.self ? [b.self] : [])]) : []); }
    if (f.b) return new Set(tiles.filter(t => [['d', t.law], ['p', t.nsg], ['r', t.vault]]
      .some(([m, id]) => id && satOfId(id) === f.b && (m === 'd' || !t.out))).map(t => t.key));
    if (f.m) return new Set(tiles.filter(t => f.m === 'd' || (!t.out && (f.m === 'p' ? !!t.s.p : t.s.r === 'protected' || t.s.r === 'restoring'))).map(t => t.key));
    return null;
  }
  // A line under a focus: lit when it is the focused tile's, the focused satellite's, the focused module's, or reaches
  // a tile the focus serves; nothing focused, every line as it is.
  function lit(f, mine, here, sat, satMod) {
    return !f || (f.a ? mine : f.b ? sat === f.b : f.m ? sat === f.m + ':arc' || satMod === f.m : here);
  }

  // SKY7 (#1282): how far right a line of the feed may reach — its rect { top, bottom, left } in the box's px: LINE_GAP
  // off the arc (radius R, centre c) at its own height — the nearest of its edges to the centre's height —, and off
  // each rect in `keep` (a label the sky draws) beside it on its right. Infinity: nothing in its way.
  function lineRight(c, R, line, keep) {
    const r = R + LINE_GAP, dy = line.bottom < c.y ? c.y - line.bottom : line.top > c.y ? line.top - c.y : 0;
    let right = dy >= r ? Infinity : c.x - Math.sqrt(r * r - dy * dy);
    for (const k of keep || []) {
      if (k.top < line.bottom && k.bottom > line.top && k.left > line.left) right = Math.min(right, k.left - LINE_GAP);
    }
    return right;
  }
  // SKY7: a list's box clipped where it would cross the arc — its rect { left, top, width, height } in the box's px: a
  // CSS clip-path, the box less the arc's disc (LINE_GAP / 2 off it: the lines' text further), "" when it does not meet it.
  function arcClip(c, R, rect) {
    const r = R + LINE_GAP / 2, x = c.x - rect.left, y = c.y - rect.top, w = Math.round(rect.width), h = Math.round(rect.height);
    const nx = Math.max(0, Math.min(x, w)), ny = Math.max(0, Math.min(y, h));
    if (!(w > 0 && h > 0) || Math.hypot(nx - x, ny - y) >= r) return '';
    const n = v => Math.round(v * 10) / 10;
    return `path(evenodd, "M0 0H${w}V${h}H0Z M${n(x - r)} ${n(y)}a${n(r)} ${n(r)} 0 1 0 ${n(2 * r)} 0a${n(r)} ${n(r)} 0 1 0 ${n(-2 * r)} 0Z")`;
  }

  // SKY17 (#1857; Jonathan 07/12, on a mockup): a satellite's name and its line, kept off what the sky draws around
  // them. Their places, in order: as drawn (`o`: the name's nx, ny, the line's sx, sy, their anchor an), the other side
  // of the ring (mirrored, the anchor turned), under it, over it (centred); `ring`: its cx, cy, r.
  function labelPlaces(o, ring) {
    const { cx, cy, r } = ring, an = { start: 'end', end: 'start' }[o.an] || 'middle';
    return [o, { nx: 2 * cx - o.nx, ny: o.ny, sx: 2 * cx - o.sx, sy: o.sy, an },
            { nx: cx, ny: cy + r + 18, sx: cx, sy: cy + r + 30, an: 'middle' },
            { nx: cx, ny: cy - r - 24, sx: cx, sy: cy - r - 12, an: 'middle' }];
  }
  // Two boxes { left, top, right, bottom } that touch: less than 3 apart side by side, 1 one over the other.
  const touch = (a, b) => a.left < b.right + 3 && b.left < a.right + 3 && a.top < b.bottom + 1 && b.top < a.bottom + 1;
  // The first of `places` where its boxes (`boxesAt(place)`, measured there) touch none of `taken`; none free, the
  // first: as drawn.
  function freePlace(places, boxesAt, taken) {
    return places.find(p => !boxesAt(p).some(m => taken.some(f => touch(m, f)))) || places[0];
  }

  // SKY25 (#2189; Jonathan 23/12, on Imladris at half a screen: « le nom à rallonge … qui passe sous live feed et live
  // feed qui passe sur … SEEN, OUT OF REACH »): nothing the sky writes under a list. `keep`, where the lists are in the
  // drawing's units: { rects: [{ x0, y0, x1, y1, disc }], view: { x0, y0, x1, y1 } } — a list's rect, less the disc of
  // radius `disc` around the centre when it is clipped there (the feed, its arc: inside, the sky shows), and the svg's
  // own box, past which nothing shows. A letter's advance, 0.62 of its size (the arc's names, JetBrains Mono's 0.6).
  const ADV = 0.62;
  // What a band of text [ya, yb] may not cross: the spans of x the lists take there, the view's edges with them.
  function barred(ya, yb, keep) {
    const out = [[-Infinity, keep.view.x0], [keep.view.x1, Infinity]];
    for (const r of keep.rects || []) {
      if (!(r.y0 < yb && r.y1 > ya)) continue;
      const dy = Math.max(Math.abs(ya - G.cy), Math.abs(yb - G.cy)), w = r.disc > dy ? Math.sqrt(r.disc * r.disc - dy * dy) : -1;
      if (w < 0 || G.cx - w >= r.x1 || G.cx + w <= r.x0) out.push([r.x0, r.x1]);
      else {
        if (r.x0 < G.cx - w) out.push([r.x0, G.cx - w]);
        if (r.x1 > G.cx + w) out.push([G.cx + w, r.x1]);
      }
    }
    return out;
  }
  // A name at (x, y) — its baseline, its anchor (start: it runs right; end: left; middle: both ways) — at `size`: whole
  // where it has the room, else cut to it, its end an ellipsis (the drawing gives it whole on hover); no room, empty.
  // keep null (no lists known): whole.
  function fitName(name, x, y, size, anchor, keep) {
    const s = String(name == null ? '' : name), chars = [...s];
    if (!keep || !chars.length) return s;
    const bars = barred(y - 0.8 * size, y + 0.3 * size, keep);
    if (bars.some(([a, b]) => a <= x && x <= b)) return '';
    const right = Math.min(...bars.filter(([a]) => a > x).map(([a]) => a)) - x;
    const left = x - Math.max(...bars.filter(([, b]) => b < x).map(([, b]) => b));
    const room = (anchor === 'end' ? left : anchor === 'middle' ? 2 * Math.min(left, right) : right) - 2;
    const k = Math.floor(room / (ADV * size));
    if (k >= chars.length) return s;
    return k >= 2 ? chars.slice(0, k - 1).join('') + '…' : k === 1 ? '…' : '';
  }
  // A sector's name along its arc (infra_sky_draw.js's arcLabel: n letters at `size`, `spacing` between them, at
  // `radius`): its middle, the nearest to the sector's own where no letter is under a list or a name (keep.rects) —
  // out from it a letter at a time, as far as its letters stay within the sector and half the gaps beside it (`gap`,
  // layout's); a name longer than them, as far as it still covers them all. No such place: its middle, as before — or
  // `miss`, given (ringFit: the name cut then).
  // The boxes its letters take, its middle at `mid` (a square per letter, about its height): what a name keeps off.
  function ringLetters(mid, n, size, spacing, radius, below) {
    const step = (size * ADV + spacing) / radius, half = step * n / 2, lift = below ? -0.35 * size : 0.35 * size, h = 0.45 * size;
    return Array.from({ length: n }, (_, i) => {
      const [x, y] = polar(mid - half + (i + 0.5) * step, radius + lift);
      return { x0: x - h, x1: x + h, y0: y - h, y1: y + h, disc: 0 };
    });
  }
  function ringPlace(a0, a1, n, size, spacing, radius, below, keep, gap = 0.16, miss) {
    const mid = (a0 + a1) / 2;
    if (!keep || !(n > 0)) return mid;
    const step = (size * ADV + spacing) / radius, half = step * n / 2, room = Math.abs((a1 - a0 + gap) / 2 - half);
    const free = m => ringLetters(m, n, size, spacing, radius, below)
      .every(r => !barred(r.y0, r.y1, keep).some(([a, b]) => a < r.x1 && b > r.x0));
    for (let d = 0; d <= room + 1e-9; d += step) {
      if (free(mid - d)) return mid - d;
      if (d && free(mid + d)) return mid + d;
    }
    return miss === undefined ? mid : miss;                // `miss` given: what it says when no place is free
  }
  // A sector's name where it goes (SKY25, review: never under a list, nor over the words of a sector already placed,
  // which `keep` then holds): whole at ringPlace's place; no place for it whole, cut as a name is — its end an ellipsis,
  // a letter at a time, at the first place its cut name is free; none even for two letters, not written (the drawing
  // gives it whole on hover). keep null (no lists known): whole at its middle. { mid, text }.
  function ringFit(a0, a1, text, size, spacing, radius, below, keep, gap = 0.16) {
    const chars = [...String(text == null ? '' : text)], mid = (a0 + a1) / 2;
    if (!keep || !chars.length) return { mid, text: chars.join('') };
    for (let k = chars.length; k >= 2; k--) {
      const at = ringPlace(a0, a1, k, size, spacing, radius, below, keep, gap, null);
      if (at !== null) return { mid: at, text: k === chars.length ? chars.join('') : chars.slice(0, k - 1).join('') + '…' };
    }
    return { mid, text: '' };
  }

  return { G, ANG, COLOR, SAT_MAX, OMEGA, polar, scaleFor, size, placeCard, sheetRest, SHEET_RESTS, skyFit, listZoom, skyLists, bubbleAt, BUBBLE_MS, RL, arcR, lineRight, arcClip, bodies, layout, planetAt, satellites, facing, reachSides, placeSatellites, satOf, satSelf,
           linesOf, RANK, TONE, route, intoSystem, SHIFT, laneOf, toPath, served, lit, selfOf, said, labelPlaces, touch, freePlace, ADV, fitName, ringPlace, ringFit, ringLetters };
})();
