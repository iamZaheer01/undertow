// Draws a case as a depth chart: accounts as marks, payments as currents, deeper blue where more money passed.

const NS = "http://www.w3.org/2000/svg";
const el = (name, attrs = {}, ...kids) => {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  e.append(...kids);
  return e;
};

// ---------- where each account goes ----------
// Money flows left to right: accounts that paid the hub sit left, accounts it paid sit right.
// Positions are in units from -1 to 1, so the chart can be resized without moving anything around.

export function layout(n, hub, pays, loop) {
  const at = new Array(n).fill(null);
  if (loop) {
    const next = new Map(pays.map(([, a, b]) => [a, b]));
    const order = [];
    for (let x = hub; x !== undefined && !order.includes(x); x = next.get(x)) order.push(x);
    if (order.length === n) {
      order.forEach((x, i) => { at[x] = polar(Math.PI + (i / n) * 2 * Math.PI, 0.8); });
      return at;
    }
  }
  const links = Array.from({ length: n }, () => new Map());
  for (const [, a, b, usd] of pays) {
    links[a].set(b, (links[a].get(b) || 0) + usd);
    links[b].set(a, (links[b].get(a) || 0) - usd);
  }
  at[hub] = { x: 0, y: 0 };
  const level = new Array(n).fill(-1);
  level[hub] = 0;
  let ring = [hub];
  const rings = [];
  while (ring.length) {
    const found = [];
    for (const a of ring) for (const b of links[a].keys()) {
      if (level[b] < 0) { level[b] = level[a] + 1; found.push([b, a]); }
    }
    if (found.length) rings.push(found);
    ring = found.map(([b]) => b);
  }
  const depth = rings.length;
  if (depth > 1 && inColumns(at, hub, rings, links)) return at;
  rings.forEach((found, k) => {
    const r = depth === 1 ? 0.8 : 0.46 + (0.5 * k) / (depth - 1);
    if (k === 0) {
      const paid = found.filter(([b]) => links[hub].get(b) > 0).map(([b]) => b);
      const payers = found.filter(([b]) => links[hub].get(b) <= 0).map(([b]) => b);
      // With money going one way only, use the whole circle rather than crowding one side.
      const half = paid.length && payers.length;
      arc(payers, Math.PI, half, r);
      arc(paid, 0, half, r);
    } else {
      // Further accounts fan out behind the account that connects them.
      const groups = new Map();
      for (const [b, a] of found) groups.set(a, [...(groups.get(a) || []), b]);
      const sorted = [...groups].map(([a, kids]) => [angle(at[a]), kids]).sort((p, q) => p[0] - q[0]);
      const total = found.length;
      const turns = [];
      let used = -Infinity;
      for (const [mid, kids] of sorted) {
        const step = Math.min(0.3, (1.9 * Math.PI) / total);
        let start = Math.max(mid - ((kids.length - 1) * step) / 2, used + step);
        for (const b of kids) { turns.push([b, start]); used = start; start += step; }
      }
      // Never let the last ones come round and land on the first.
      const from = turns[0][1], squeeze = Math.min(1, (2 * Math.PI * (1 - 1 / total)) / (turns.at(-1)[1] - from || 1));
      for (const [b, turn] of turns) at[b] = polar(from + (turn - from) * squeeze, r);
    }
  });
  return depth > 1 ? fill(at) : at;

  function arc(list, mid, half, r) {
    const m = list.length;
    const spread = half ? Math.min(0.82 * Math.PI, m * 0.42) : (2 * Math.PI * (m - 1)) / Math.max(m, 1);
    list.forEach((b, i) => {
      const crowded = m > (half ? 13 : 26) && i % 2; // two staggered rows when there are many
      at[b] = polar(mid + (m === 1 ? 0 : -spread / 2 + (spread * i) / (m - 1)), crowded ? r * 0.76 : r);
    });
  }
}

// Several steps of money with few accounts in each: one column per step, always flowing to the right.
function inColumns(at, hub, rings, links) {
  const column = new Map([[hub, 0]]);
  for (const found of rings) for (const [b, a] of found) column.set(b, column.get(a) + (links[a].get(b) > 0 ? 1 : -1));
  const columns = new Map();
  for (const [x, c] of column) columns.set(c, [...(columns.get(c) || []), x]);
  if (columns.size < 3 || Math.max(...[...columns.values()].map((c) => c.length)) > 16) return false;
  const first = Math.min(...columns.keys()), steps = columns.size - 1;
  const y = new Map();
  // Start next to the hub and work outwards, keeping accounts level with the ones they deal with.
  for (const c of [...columns.keys()].sort((p, q) => Math.abs(p) - Math.abs(q))) {
    const pull = (x) => {
      const known = [...links[x].keys()].filter((k) => y.has(k)).map((k) => y.get(k));
      return known.length ? known.reduce((p, q) => p + q, 0) / known.length : 0;
    };
    const list = columns.get(c).map((x) => [pull(x), x]).sort((p, q) => p[0] - q[0]);
    list.forEach(([, x], i) => {
      const m = list.length, t = m === 1 ? 0 : (2 * i) / (m - 1) - 1;
      y.set(x, t * Math.min(0.95, m * 0.16));
      // A slight bow keeps payments inside one column apart.
      at[x] = { x: -0.92 + (1.84 * (c - first)) / steps + 0.07 * (1 - t * t) * Math.sign(c || 1), y: y.get(x) };
    });
  }
  return true;
}

// Stretch a lopsided drawing to use the space there is.
function fill(at) {
  const span = (k) => { const v = at.map((p) => p[k]); return [Math.min(...v), Math.max(...v)]; };
  const [x0, x1] = span("x"), [y0, y1] = span("y");
  const sx = Math.min(1.8, 1.9 / (x1 - x0 || 1)), sy = Math.min(1.8, 1.9 / (y1 - y0 || 1));
  return at.map((p) => ({ x: (p.x - (x0 + x1) / 2) * sx, y: (p.y - (y0 + y1) / 2) * sy }));
}

const polar = (a, r) => ({ x: Math.cos(a) * r, y: Math.sin(a) * r });
const angle = (p) => Math.atan2(p.y, p.x);

// Accounts the case missed go in the free space at the edge, close to an account they dealt with.
export function placeMissed(at, missed, pays) {
  const all = [...at];
  const slots = Array.from({ length: 48 }, (_, i) => polar((i / 48) * 2 * Math.PI, 0.99));
  const todo = new Set(missed);
  while (todo.size) {
    let pick = null, near = null;
    for (const m of todo) {
      const p = pays.find(([, a, b]) => (a === m && all[b]) || (b === m && all[a]));
      if (p) { pick = m; near = all[p[1] === m ? p[2] : p[1]]; break; }
    }
    if (pick === null) { pick = [...todo][0]; near = { x: 0, y: 0.5 }; }
    let best = null, score = -Infinity;
    for (const s of slots) {
      const room = Math.min(...all.filter(Boolean).map((q) => Math.hypot(q.x - s.x, q.y - s.y)));
      const value = Math.min(room, 0.26) * 6 - Math.hypot(near.x - s.x, near.y - s.y);
      if (value > score) { score = value; best = s; }
    }
    all[pick] = best;
    todo.delete(pick);
  }
  return all;
}

// ---------- depth contours ----------

const LEVELS = [0.07, 0.15, 0.25, 0.37, 0.51, 0.67, 0.84];
const CELL = 9;

function field(points, w, h) {
  // A border of zeros closes every contour at the edge.
  const cols = Math.ceil(w / CELL) + 3, rows = Math.ceil(h / CELL) + 3;
  const f = new Float32Array(cols * rows);
  for (const { x, y, m, s } of points) {
    const reach = s * 2.8;
    const c0 = Math.max(1, Math.floor((x - reach) / CELL) + 1), c1 = Math.min(cols - 2, Math.ceil((x + reach) / CELL) + 1);
    const r0 = Math.max(1, Math.floor((y - reach) / CELL) + 1), r1 = Math.min(rows - 2, Math.ceil((y + reach) / CELL) + 1);
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
      const dx = (c - 1) * CELL - x, dy = (r - 1) * CELL - y;
      f[r * cols + c] += m * Math.exp(-(dx * dx + dy * dy) / (2 * s * s));
    }
  }
  return { f, cols, rows };
}

// Marching squares, with the pieces joined into closed loops so they can be filled.
function contour({ f, cols, rows }, level) {
  const next = new Map();
  const key = (r, c, side) => (r * cols + c) * 2 + side; // side 0: edge to the right, side 1: edge down
  const where = (k) => {
    const side = k % 2, i = (k - side) / 2, r = Math.floor(i / cols), c = i % cols;
    const a = f[i], b = f[side ? i + cols : i + 1], t = (level - a) / (b - a);
    return [((side ? c : c + t) - 1) * CELL, ((side ? r + t : r) - 1) * CELL];
  };
  for (let r = 0; r < rows - 1; r++) for (let c = 0; c < cols - 1; c++) {
    const i = r * cols + c;
    const code = (f[i] >= level) | ((f[i + 1] >= level) << 1) | ((f[i + cols + 1] >= level) << 2) | ((f[i + cols] >= level) << 3);
    if (code === 0 || code === 15) continue;
    const T = key(r, c, 0), R = key(r, c + 1, 1), B = key(r + 1, c, 0), L = key(r, c, 1);
    // Each piece keeps the deep side on its right, so pieces always join head to tail.
    const cut = { 1: [L, T], 2: [T, R], 3: [L, R], 4: [R, B], 5: [L, T, R, B], 6: [T, B], 7: [L, B], 8: [B, L], 9: [B, T], 10: [T, R, B, L], 11: [B, R], 12: [R, L], 13: [R, T], 14: [T, L] }[code];
    for (let j = 0; j < cut.length; j += 2) next.set(cut[j], cut[j + 1]);
  }
  let d = "";
  while (next.size) {
    const start = next.keys().next().value;
    let k = start, first = true;
    while (next.has(k)) {
      const [x, y] = where(k);
      d += `${first ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
      first = false;
      const to = next.get(k);
      next.delete(k);
      k = to;
    }
    d += "Z";
  }
  return d;
}

// ---------- the chart ----------

export class Chart {
  constructor(svg, onPick) {
    this.svg = svg;
    this.onPick = onPick; // without it the map is only a picture
    this.at_key = null; // the account the keyboard is on
    this.watch = new ResizeObserver(() => this.data && this.draw());
    this.watch.observe(svg.parentElement);
  }

  stop() { this.watch.disconnect(); }

  /* data: { accounts, hub, pays, at, later:Set, bad:Set|null, missedFrom, missedPays }
     view: { upTo, picked, flow, plain }. flow: show the money moving. plain: no account numbers. */
  show(data, view) { this.data = data; this.view = view; this.draw(); }

  draw() {
    const { accounts, hub, pays, at, later, bad, missedPays } = this.data;
    const { upTo, picked = null, flow, plain } = this.view;
    const box = this.svg.parentElement;
    if (!box) return; // taken off the page
    const w = box.clientWidth, h = box.clientHeight;
    if (!w || !h) return;
    const small = w < 520;
    const px = (p) => ({ x: w / 2 + p.x * (w / 2 - (plain ? 22 : small ? 40 : 74)), y: h / 2 + p.y * (h / 2 - (plain ? 22 : 34)) });
    const spots = at.map(px);
    this.svg.setAttribute("viewBox", `0 0 ${w} ${h}`);

    // Payments between the same two accounts, in the same direction, share one line.
    const edges = new Map();
    const add = (p, i, missed) => {
      const k = `${p[1]}>${p[2]}`;
      const e = edges.get(k) || { a: p[1], b: p[2], usd: 0, later: true, bad: false, missed: true, seen: false };
      e.usd += p[3];
      e.later &&= !missed && later.has(i);
      e.bad ||= missed || Boolean(bad?.has(i));
      e.missed &&= missed;
      e.seen ||= missed || i < upTo;
      edges.set(k, e);
    };
    pays.forEach((p, i) => add(p, i, false));
    missedPays.forEach((p) => add(p, -1, true));

    const biggest = Math.max(...pays.map((p) => p[3]), 1);
    const weight = (usd) => 0.25 + 0.75 * Math.max(0, 1 + Math.log10(Math.max(usd, 0.01) / biggest) / 4);
    const curve = (e) => {
      const p = spots[e.a], q = spots[e.b], len = Math.hypot(q.x - p.x, q.y - p.y) || 1;
      const bend = Math.min(26, len * 0.1);
      const m = { x: (p.x + q.x) / 2 - ((q.y - p.y) / len) * bend, y: (p.y + q.y) / 2 + ((q.x - p.x) / len) * bend };
      return { p, m, q };
    };
    const on = ({ p, m, q }, t) => ({
      x: (1 - t) ** 2 * p.x + 2 * t * (1 - t) * m.x + t * t * q.x,
      y: (1 - t) ** 2 * p.y + 2 * t * (1 - t) * m.y + t * t * q.y,
    });

    // Depth: every payment adds to its line and to both of its accounts.
    const scale = Math.min(w, h) / 460;
    const pool = (some) => some.flatMap((p) => {
      const c = curve({ a: p[1], b: p[2] }), m = weight(p[3]);
      return [...Array(9)].map((_, i) => ({ ...on(c, i / 8), m: m * (i % 8 ? 0.34 : 0.8), s: (i % 8 ? 24 : 34) * scale }));
    });
    const whole = field(pool(pays), w, h);
    const deepest = Math.max(...whole.f) || 1;
    const now = upTo >= pays.length ? whole : field(pool(pays.slice(0, upTo)), w, h);
    const depth = el("g", { "aria-hidden": "true" }, ...LEVELS.map((l) => el("path", { class: "depth", d: contour(now, l * deepest) })));

    const lines = el("g", { "aria-hidden": "true" });
    const radius = (i) => (i === hub ? 9 : accounts.length > 40 ? 4.5 : 6);
    for (const e of edges.values()) {
      if (!e.seen) continue;
      const c = curve(e), { m, q } = c;
      const len = Math.hypot(q.x - m.x, q.y - m.y) || 1, ux = (q.x - m.x) / len, uy = (q.y - m.y) / len;
      const wide = 0.8 + 2 * weight(e.usd), gap = radius(e.b) + 2, tip = { x: q.x - ux * gap, y: q.y - uy * gap };
      const size = 5 + wide, base = { x: tip.x - ux * size, y: tip.y - uy * size }, side = size * 0.45;
      const cls = ["edge"];
      if (bad) cls.push(e.bad ? "edge--bad" : "edge--quiet", ...(e.missed ? ["edge--missed"] : []));
      else if (e.later) cls.push("edge--later");
      if (picked !== null && e.a !== picked && e.b !== picked) cls.push("dim");
      lines.append(el("g", { class: cls.join(" ") },
        el("path", { d: `M${c.p.x} ${c.p.y}Q${m.x} ${m.y} ${base.x} ${base.y}`, "stroke-width": wide.toFixed(2) }),
        ...(flow ? [el("path", { class: "flow", d: `M${c.p.x} ${c.p.y}Q${m.x} ${m.y} ${base.x} ${base.y}`, "stroke-width": (wide + 2.6).toFixed(2) })] : []),
        el("path", { class: "head", d: `M${tip.x} ${tip.y}L${base.x - uy * side} ${base.y + ux * side}L${base.x + uy * side} ${base.y - ux * side}Z` })));
    }

    const near = new Set([picked]);
    const seen = new Set([hub]);
    for (const e of edges.values()) {
      if (e.a === picked) near.add(e.b);
      if (e.b === picked) near.add(e.a);
      if (e.seen) seen.add(e.a).add(e.b);
    }
    const marks = el("g");
    const labelAll = !plain && accounts.length <= (small ? 14 : 30);
    const taken = [];
    const order = spots.map((_, i) => i).sort((a, b) => (b === picked) - (a === picked) || (b === hub) - (a === hub) || a - b);
    order.forEach((i) => {
      const p = spots[i];
      const r = radius(i), missed = i >= this.data.missedFrom;
      const cls = ["node"];
      if (i === hub) cls.push("node--hub");
      if (missed) cls.push("node--missed");
      if (i === picked) cls.push("node--picked");
      if (!seen.has(i)) cls.push("node--unseen");
      else if (picked !== null && !near.has(i)) cls.push("dim");
      const code = accounts[i].split("_").pop();
      const g = el("g", { class: cls.join(" ") }, el("circle", { class: "hit", cx: p.x, cy: p.y, r: 14 }), el("circle", { class: "dot", cx: p.x, cy: p.y, r }));
      if (labelAll || (!plain && (i === hub || i === picked))) {
        const right = p.x >= w / 2 - 2, middle = i === hub || Math.abs(p.x - w / 2) < w * 0.12;
        const text = middle
          ? { x: p.x, y: p.y + (p.y < h / 2 - 4 ? -r - 7 : r + 15), "text-anchor": "middle" }
          : { x: p.x + (right ? r + 6 : -r - 6), y: p.y + 4, "text-anchor": right ? "start" : "end" };
        const shown = small ? code.slice(-4) : code, long = shown.length * 6.7;
        const left = text.x - (text["text-anchor"] === "middle" ? long / 2 : text["text-anchor"] === "end" ? long : 0);
        const box = [left, text.y - 10, left + long, text.y + 2];
        const hits = taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])
          || spots.some((q, k) => k !== i && q.x > box[0] - 5 && q.x < box[2] + 5 && q.y > box[1] - 5 && q.y < box[3] + 5);
        if (!hits || i === picked) { taken.push(box); g.append(el("text", text, shown)); }
      }
      g.append(el("title", {}, `Account ${code}`));
      if (this.onPick) {
        g.setAttribute("role", "button");
        g.setAttribute("aria-pressed", String(i === picked));
        g.setAttribute("aria-label", `Account ${code}${i === hub ? ", the central one" : ""}${missed ? ", missed by the case" : ""}`);
        g.setAttribute("tabindex", i === (spots[this.at_key] ? this.at_key : hub) ? "0" : "-1");
        g.dataset.i = i;
        g.addEventListener("click", () => { this.at_key = i; this.onPick(i === picked ? null : i); });
        g.addEventListener("keydown", (e) => this.key(e, i, spots));
      }
      marks.append(g);
    });
    const held = this.svg.contains(document.activeElement);
    this.svg.replaceChildren(depth, lines, marks);
    if (held) this.focus(this.at_key ?? hub);
  }

  focus(i) { this.svg.querySelector(`[data-i="${i}"]`)?.focus({ preventScroll: true }); }

  // One tab stop for the whole map. The arrow keys move to the nearest account in that direction.
  key(e, i, spots) {
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      this.at_key = i;
      this.onPick(i === this.view.picked ? null : i);
    } else if (way) {
      e.preventDefault();
      let best = null, least = Infinity;
      spots.forEach((p, k) => {
        const along = (p.x - spots[i].x) * way[0] + (p.y - spots[i].y) * way[1];
        const off = Math.abs((p.x - spots[i].x) * way[1]) + Math.abs((p.y - spots[i].y) * way[0]);
        if (k !== i && along > 1 && along + 2 * off < least) { least = along + 2 * off; best = k; }
      });
      if (best === null) return;
      this.svg.querySelector(`[data-i="${i}"]`)?.setAttribute("tabindex", "-1");
      this.at_key = best;
      this.svg.querySelector(`[data-i="${best}"]`)?.setAttribute("tabindex", "0");
      this.focus(best);
    }
  }
}
