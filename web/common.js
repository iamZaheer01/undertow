// Words, numbers and small helpers used by both pages.
import { placeMissed } from "./chart.js";

export const $ = (id) => document.getElementById(id);

export function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "value") e.value = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return e;
}

export function svg(label) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("role", "group");
  s.setAttribute("aria-label", label);
  return s;
}

export const count = (n, one, many = `${one}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
export const usd = (x) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: x < 10 ? 2 : 0 }).format(x);

const format = (options) => new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", ...options });
export const DAY = format({ weekday: "short", day: "numeric", month: "short", year: "numeric" });
export const SHORT = format({ day: "numeric", month: "short" });
const CLOCK = format({ hour: "2-digit", minute: "2-digit" });
export const when = (minute) => { const d = new Date(minute * 60000); return `${SHORT.format(d)}, ${CLOCK.format(d)}`; };

export const PATTERN = { fan_out: "One account paid many", fan_in: "Many accounts paid one", loop: "Money went in a loop", both: "Collected and paid out" };
export const KIND = {
  cycle: "the money goes in a circle",
  "fan-in": "many accounts pay one",
  "fan-out": "one account pays many",
  "gather-scatter": "many accounts pay one, which pays many others",
  "scatter-gather": "one account pays many, which all pay one",
  bipartite: "one group of accounts pays another group",
  stack: "money moves through layers of accounts",
  random: "money hops from account to account",
};

/** What the map needs for a case, with the ring's missing accounts added once the answer is known. */
export function picture(c, answer) {
  let { accounts, at } = c, missedPays = [];
  if (answer?.ring) {
    // The ring is numbered separately, so match its accounts to the ones on the map.
    const ring = answer.ring, known = new Map(accounts.map((n, i) => [n, i]));
    accounts = [...accounts];
    for (const n of ring.accounts) if (!known.has(n)) { known.set(n, accounts.length); accounts.push(n); }
    const to = ring.accounts.map((n) => known.get(n));
    missedPays = ring.transfers.filter((_, i) => !ring.shown[i]).map(([t, s, d, x]) => [t, to[s], to[d], x]);
    at = placeMissed(at, accounts.slice(c.accounts.length).map((_, i) => c.accounts.length + i), missedPays);
  }
  return {
    accounts, at, missedPays, hub: c.hub, pays: c.transfers, later: new Set(c.added),
    bad: answer ? new Set(answer.laundering) : null, missedFrom: c.accounts.length,
  };
}

/** Plays a case's payments one by one. `c.upTo` is how many are showing. */
export function replayer(c, draw, button) {
  let timer = null;
  const pause = () => {
    clearInterval(timer);
    timer = null;
    c.playing = false;
    button.textContent = "Replay";
  };
  const toggle = () => {
    if (timer) { pause(); return draw(); }
    if (c.upTo >= c.transfers.length) c.upTo = 1;
    c.playing = true;
    button.textContent = "Pause";
    draw();
    timer = setInterval(() => {
      c.upTo += 1;
      if (c.upTo >= c.transfers.length) pause();
      draw();
    }, Math.max(120, Math.min(700, 7000 / c.transfers.length)));
  };
  return { toggle, pause };
}
