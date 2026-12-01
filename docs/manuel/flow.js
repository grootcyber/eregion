/* Inside Glorfindel (MAN4, #1403): the flow of the product on a single line, one brick per stage, each
   unfolding in place into its parts. It reads flow.json (the stages, written by hand, checked by
   tests/unit/test_manuel_flow.py) and modules.json (the state of each lot a part names); nothing else.
   Everything is drawn as SVG nodes, its text by textContent; a class only from the closed lists below; no
   style attribute (the page's policy). The line scrolls in its own frame, never the page. */
"use strict";
(() => {
  const NS = "http://www.w3.org/2000/svg";
  const PITCH = 244, W = 212, BW = 184, PC = 214, BH = 156, LINE = 16, TOP = 44;
  const KINDS = new Set(["code", "ia", "garde", "humain"]);
  const ROWS = new Set(["m", "u", "d"]);
  const SIDES = new Set(["l", "r", "t", "b"]);
  // A lot's state, the manual's words; the worst lot of a part says the part's.
  const ORDER = ["prevue", "dev", "relecture", "main", "livree"];
  const SAID = { prevue: "planned", dev: "in development", relecture: "in review", main: "on main, not released yet" };

  const $ = (id) => document.getElementById(id);
  const svg = $("flow-svg"), frame = $("flow-scroll"), range = $("flow-range"), all = $("flow-all");
  const chips = $("flow-chips"), msg = $("flow-msg");
  if (!svg || !frame) return;

  let stages = [], returns = [], returnsFrom = "", probe = null, open = [], secX = [];
  const best = new Map();   // lot -> its most advanced state on the manual

  const str = (v) => (typeof v === "string" ? v : "");
  const lines = (v) => (Array.isArray(v) ? v.filter((x) => typeof x === "string").slice(0, 12) : []);
  const lotsOf = (v) => (Array.isArray(v) ? v.filter((x) => typeof x === "string" && /^[A-Z][\w-]{0,20}$/.test(x)) : []);

  function el(tag, attrs, text) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }

  // A part's state: "coming" as flow.json says it, else the worst of its lots on the manual ("" = released).
  function stateOf(node) {
    if (node.state === "coming") return "coming";
    let worst = "";
    for (const lot of node.lots) {
      const s = best.get(lot);
      if (!s) continue;
      if (!worst || ORDER.indexOf(s) < ORDER.indexOf(worst)) worst = s;
    }
    return worst === "livree" ? "" : worst;
  }
  function tagsOf(node) {
    const out = [];
    if (node.switch) out.push({ cls: "f-off", text: `off: ${node.switch}` });
    const s = stateOf(node);
    if (s === "coming") out.push({ cls: "f-soon", text: "coming" });
    else if (SAID[s]) out.push({ cls: "f-soon", text: SAID[s] });
    return out;
  }
  const notYet = (node) => !!stateOf(node);

  function read(data) {
    const list = (x) => (Array.isArray(x) ? x : []);
    stages = list(data.stages).filter((s) => s && KINDS.has(s.kind)).map((s) => ({
      id: str(s.id), name: str(s.name), kind: s.kind, lots: lotsOf(s.lots), gist: lines(s.gist),
      spine: list(s.spine).filter((x) => typeof x === "string"),
      nodes: list(s.nodes).filter((n) => n && KINDS.has(n.kind) && ROWS.has(n.row) && Number.isInteger(n.col)
        && n.col >= 0 && n.col < 8).map((n) => ({
        id: str(n.id), col: n.col, row: n.row, kind: n.kind, title: str(n.title), lines: lines(n.lines),
        lots: lotsOf(n.lots), switch: /^[A-Z][A-Z_]{2,40}$/.test(str(n.switch)) ? n.switch : "",
        state: n.state === "coming" ? "coming" : "" })),
      arrows: list(s.arrows).filter((a) => Array.isArray(a) && SIDES.has(a[1]) && SIDES.has(a[3])),
    }));
    returns = list(data.returns).filter((r) => r && typeof r.to === "string" && typeof r.stage === "string");
    returnsFrom = str(data.returns_from);
    probe = data.probe && typeof data.probe.from === "string" && typeof data.probe.to === "string" ? data.probe : null;
    open = stages.map(() => false);
  }

  function render() {
    svg.replaceChildren();
    const defs = el("defs");
    for (const [id, cls] of [["f-ah", "f-head"], ["f-ah-learn", "f-head learn"], ["f-ah-probe", "f-head probe"]]) {
      const m = el("marker", { id, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7,
        orient: "auto-start-reverse" });
      m.append(el("path", { class: cls, d: "M0 0 L10 5 L0 10 z" }));
      defs.append(m);
    }
    svg.append(defs);
    const height = (n) => { const k = tagsOf(n).length; return 40 + LINE * n.lines.length + (k ? 15 * k + 3 : 0); };
    let upMax = 0;
    stages.forEach((s, i) => { if (open[i]) s.nodes.forEach((n) => { if (n.row === "u") upMax = Math.max(upMax, height(n)); }); });
    const MAIN = TOP + 24 + (upMax ? upMax + 40 : 0), SPINE = MAIN + 26;
    const pos = {}, bricks = [], spine = [];
    let cur = 20, mainBottom = MAIN + BH;
    secX = [];
    stages.forEach((s, i) => {
      secX[i] = cur;
      if (!open[i]) {
        bricks[i] = { x: cur, y: MAIN, w: BW, h: BH };
        spine.push({ x: cur, w: BW });
        cur += PC;
        return;
      }
      const base = cur + 14;
      let cols = 1;
      for (const n of s.nodes) {
        const h = height(n);
        pos[n.id] = { x: base + n.col * PITCH, y: n.row === "m" ? MAIN : n.row === "u" ? MAIN - 40 - h : 0, w: W, h, n, i };
        cols = Math.max(cols, n.col + 1);
        if (n.row === "m") mainBottom = Math.max(mainBottom, MAIN + h);
      }
      for (const id of s.spine) if (pos[id]) spine.push({ x: pos[id].x, w: W });
      cur = base + (cols - 1) * PITCH + W + 14 + 32;
    });
    const DOWN = mainBottom + 48;
    let bottom = mainBottom;
    for (const p of Object.values(pos)) { if (p.n.row === "d") p.y = DOWN; bottom = Math.max(bottom, p.y + p.h); }
    const H = bottom + 86, TW = cur + 10;
    svg.setAttribute("width", TW); svg.setAttribute("height", H); svg.setAttribute("viewBox", `0 0 ${TW} ${H}`);
    const bands = el("g"), linesG = el("g"), boxes = el("g");
    svg.append(bands, linesG, boxes);

    const P = (id, side) => {
      const p = pos[id];
      const midY = p.n.row === "m" ? SPINE : p.y + p.h / 2;
      if (side === "r") return [p.x + p.w, midY];
      if (side === "l") return [p.x, midY];
      if (side === "t") return [p.x + p.w / 2, p.y];
      return [p.x + p.w / 2, p.y + p.h];
    };
    const line = (d, cls, head = "f-ah") => linesG.append(el("path", head ? { class: `f-line ${cls || ""}`, d,
      "marker-end": `url(#${head})` } : { class: `f-line ${cls || ""}`, d }));
    const arrow = (a, sa, b, sb, dash) => {
      if (!pos[a] || !pos[b]) return;
      const [sx, sy] = P(a, sa), [dx, dy] = P(b, sb);
      let d;
      if (sa === "r" && sb === "l") d = Math.abs(sy - dy) < 1 ? `M${sx} ${sy} H${dx - 2}` : `M${sx} ${sy} H${(sx + dx) / 2} V${dy} H${dx - 2}`;
      else if ("bt".includes(sa) && "bt".includes(sb)) {
        const end = dy > sy ? dy - 2 : dy + 2;
        const mid = dy > sy ? sy + (dy - sy) / 2 : sy - (sy - dy) / 2;
        d = Math.abs(sx - dx) < 1 ? `M${sx} ${sy} V${end}` : `M${sx} ${sy} V${mid} H${dx} V${end}`;
      } else if (sa === "r" && "tb".includes(sb)) d = `M${sx} ${sy} H${dx} V${sb === "t" ? dy - 2 : dy + 2}`;
      else d = `M${sx} ${sy} V${dy} H${dx - 2}`;
      line(d, dash ? "dash" : "");
    };
    for (let j = 0; j + 1 < spine.length; j++) line(`M${spine[j].x + spine[j].w} ${SPINE} H${spine[j + 1].x - 2}`);
    stages.forEach((s, i) => { if (open[i]) s.arrows.forEach((a) => arrow(a[0], a[1], a[2], a[3], a[4] === "dash")); });

    // Where a part sits: itself when its stage is open, its stage's brick when it is folded.
    const stageOf = (id) => stages.findIndex((s) => s.nodes.some((n) => n.id === id));
    const at = (id) => {
      if (pos[id]) return { x: pos[id].x + W / 2, top: pos[id].y, bottom: pos[id].y + pos[id].h };
      const i = stageOf(id);
      return i < 0 || !bricks[i] ? null : { x: bricks[i].x + BW / 2, top: bricks[i].y, bottom: bricks[i].y + BH };
    };
    // What learning feeds back, along the bottom.
    const from = at(returnsFrom);
    const targets = returns.map((r) => ({ r, p: at(r.to) })).filter((t) => t.p);
    if (from && targets.length) {
      const ry = H - 24;
      const xs = targets.map((t) => t.p.x);
      line(`M${from.x} ${from.bottom} V${ry} H${Math.min(...xs)}`, "learn", "");
      for (const t of targets) {
        line(`M${t.p.x} ${ry} V${ry - 16}`, "learn", "f-ah-learn");
        linesG.append(el("text", { class: "f-lab learn", x: t.p.x + 8, y: ry - 6 }, `↺ ${str(t.r.label)}`));
      }
    }
    // The weekly probe watches the model that decides, along the top.
    const pf = probe && at(probe.from), pt = probe && at(probe.to);
    if (pf && pt) {
      const ty = 18;
      // Off the middle of the probe's box: its open stage's header sits above that middle.
      line(`M${pf.x + 60} ${pf.top} V${ty} H${pt.x} V${pt.top - 2}`, "probe", "f-ah-probe");
      linesG.append(el("text", { class: "f-lab probe", x: Math.min(pf.x, pt.x) + 10, y: ty + 15 }, `↻ ${str(probe.label)}`));
    }

    const groups = stages.map((s, i) => {
      const label = `${i + 1} · ${s.name}`;
      if (!open[i]) {
        const b = bricks[i];
        const g = el("g", { class: "f-hit", role: "button", tabindex: 0, "aria-expanded": "false",
          "aria-label": `${label}: unfold` });
        g.append(el("rect", { class: `f-box k-${s.kind}`, x: b.x, y: b.y, width: b.w, height: b.h, rx: 10 }));
        g.append(el("text", { class: "f-t", x: b.x + 12, y: b.y + 24 }, label));
        s.gist.slice(0, 4).forEach((l, j) => g.append(el("text", { class: "f-s", x: b.x + 12, y: b.y + 46 + LINE * j }, l)));
        const lots = s.lots.length > 3 ? `${s.lots.slice(0, 3).join(" · ")} +${s.lots.length - 3}` : s.lots.join(" · ");
        g.append(el("text", { class: "f-m", x: b.x + 12, y: b.y + b.h - 30 }, lots));
        g.append(el("text", { class: "f-x", x: b.x + 12, y: b.y + b.h - 12 }, "▸ unfold"));
        hook(g, i);
        boxes.append(g);
        return g;
      }
      const ps = s.nodes.map((n) => pos[n.id]);
      const x0 = Math.min(...ps.map((p) => p.x)) - 14, x1 = Math.max(...ps.map((p) => p.x + p.w)) + 14;
      const y0 = Math.min(...ps.map((p) => p.y)) - 38, y1 = Math.max(...ps.map((p) => p.y + p.h)) + 14;
      bands.append(el("rect", { class: "f-band", x: x0, y: y0, width: x1 - x0, height: y1 - y0, rx: 12 }));
      const g = el("g", { class: "f-hit", role: "button", tabindex: 0, "aria-expanded": "true",
        "aria-label": `${label}: fold` });
      g.append(el("rect", { class: "f-head-hit", x: x0, y: y0, width: x1 - x0, height: 30, rx: 12 }));
      g.append(el("text", { class: "f-hd", x: x0 + 14, y: y0 + 20 }, `${label.toUpperCase()} · ${s.lots.join(" · ")}`));
      g.append(el("text", { class: "f-x", x: x1 - 14, y: y0 + 20, "text-anchor": "end" }, "▾ fold"));
      hook(g, i);
      bands.append(g);
      for (const p of ps) {
        const n = p.n, tags = tagsOf(n);
        boxes.append(el("rect", { class: `f-box k-${n.kind}${n.switch ? " off" : ""}${notYet(n) ? " soon" : ""}`,
          x: p.x, y: p.y, width: p.w, height: p.h, rx: 8 }));
        boxes.append(el("text", { class: "f-t", x: p.x + 12, y: p.y + 22 }, n.title));
        let y = p.y + 22;
        for (const tag of tags) {
          y += 15;
          boxes.append(el("text", { class: `f-tag ${tag.cls}`, x: p.x + 12, y: y + 2 }, tag.text));
        }
        if (tags.length) y += 3;
        n.lines.forEach((l, j) => boxes.append(el("text", { class: "f-s", x: p.x + 12, y: y + 20 + LINE * j }, l)));
      }
      return g;
    });
    all.textContent = open.every(Boolean) ? "Fold all" : "Expand all";
    all.setAttribute("aria-pressed", String(open.every(Boolean)));
    sync();
    return groups;
  }

  function hook(g, i) {
    const act = (restoreFocus) => {
      open[i] = !open[i];
      const groups = render();
      if (restoreFocus) groups[i].focus({ preventScroll: true });
      if (open[i]) go(i);
    };
    g.addEventListener("click", () => act(false));
    g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act(true); } });
  }
  const max = () => Math.max(1, frame.scrollWidth - frame.clientWidth);
  function go(i) {
    const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    frame.scrollTo({ left: Math.max(0, secX[i] - 20), behavior: reduce ? "auto" : "smooth" });
  }
  function sync() { range.value = String(Math.round(frame.scrollLeft / max() * 1000)); }

  function renderChips() {
    chips.replaceChildren(...stages.map((s, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip";
      b.textContent = `${i + 1} · ${s.name}`;
      b.addEventListener("click", () => { if (!open[i]) { open[i] = true; render(); } go(i); });
      return b;
    }));
  }

  range.addEventListener("input", () => { frame.scrollLeft = Number(range.value) / 1000 * max(); });
  frame.addEventListener("scroll", sync, { passive: true });
  all.addEventListener("click", () => { open.fill(!open.every(Boolean)); render(); });

  async function getJSON(url) {
    const r = await fetch(url, { cache: "no-cache", credentials: "omit" });
    if (!r.ok) throw new Error(url);
    return r.json();
  }

  async function start() {
    let data;
    try {
      data = await getJSON("flow.json");
    } catch {
      msg.textContent = "flow.json cannot be read here: open the page on the project's site.";
      return;
    }
    try {
      const manual = await getJSON("modules.json");
      for (const b of Array.isArray(manual.briques) ? manual.briques : []) {
        if (!b || !ORDER.includes(b.etat)) continue;
        for (const lot of lotsOf(b.lots)) {
          const was = best.get(lot);
          if (!was || ORDER.indexOf(b.etat) > ORDER.indexOf(was)) best.set(lot, b.etat);
        }
      }
    } catch { /* without the manual, no part says its state: the flow still reads */ }
    read(data && typeof data === "object" ? data : {});
    if (!stages.length) { msg.textContent = "flow.json holds no stage."; return; }
    msg.textContent = best.size ? "Each part's state as the manual says it." : "The manual cannot be read: no part says its state.";
    renderChips();
    render();
  }
  start();
})();
