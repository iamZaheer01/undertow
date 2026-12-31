import { Chart, layout, placeMissed } from "./chart.js";

// ---------- small helpers ----------
const $ = (id) => document.getElementById(id);
function h(tag, props = {}, ...kids) {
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
const count = (n, one, many = `${one}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
const usd = (x) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: x < 10 ? 2 : 0 }).format(x);
const format = (options) => new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", ...options });
const DAY = format({ weekday: "short", day: "numeric", month: "short", year: "numeric" });
const SHORT = format({ day: "numeric", month: "short" });
const CLOCK = format({ hour: "2-digit", minute: "2-digit" });
const HERE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const when = (minute) => { const d = new Date(minute * 60000); return `${SHORT.format(d)}, ${CLOCK.format(d)}`; };
const PATTERN = { fan_out: "One account paid many", fan_in: "Many accounts paid one", loop: "Money went in a loop", both: "Collected and paid out" };
const STATUS = { open: "Open", review: "In review", reported: "Suspicious", cleared: "No concern" };
const KIND = {
  cycle: "the money goes in a circle",
  "fan-in": "many accounts pay one",
  "fan-out": "one account pays many",
  "gather-scatter": "many accounts pay one, which pays many others",
  "scatter-gather": "one account pays many, which all pay one",
  bipartite: "one group of accounts pays another group",
  stack: "money moves through layers of accounts",
  random: "money hops from account to account",
};
const closed = (s) => s === "reported" || s === "cleared";
const SHOW = { all: ["All", () => true], open: ["Open", (s) => s === "open"], review: ["Review", (s) => s === "review"], closed: ["Closed", closed] };
const wide = matchMedia("(min-width: 60.01rem)");

async function api(path, body) {
  let r;
  try {
    r = await fetch(`api/${path}`, body && { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new Error("The desk server is not answering. Check that it is still running, then try again.");
  }
  if (!r.ok) {
    const detail = (await r.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : `The server refused that (error ${r.status}).`);
  }
  return r.json();
}

// ---------- state: the address bar holds the day, the case and the filter ----------
let days = [];
let queue = [];
let current = null; // the open case, with what the screen is showing of it
let chart = null;
let timer = null;
const url = () => Object.fromEntries(new URLSearchParams(location.search));
function go(change, replace) {
  const next = { ...url(), ...change };
  for (const k of Object.keys(next)) if (!next[k] || (k === "show" && next[k] === "all")) delete next[k];
  history[replace ? "replaceState" : "pushState"](null, "", `?${new URLSearchParams(next)}`);
  return route();
}
const link = (change) => `?${new URLSearchParams({ ...url(), ...change })}`;

let turn = 0;
async function route(force) {
  const mine = ++turn;
  let { day, case: id } = url();
  if (!days.some((d) => d.day === day)) {
    day = (days.find((d) => d.closed < d.cases) || days[0]).day;
    return go({ day, case: "" }, true);
  }
  $("day").value = day;
  $("day-back").disabled = day === days[0].day;
  $("day-next").disabled = day === days.at(-1).day;
  if (force || queue[0]?.day !== day) {
    queue = [];
    $("queue").replaceChildren(...Array.from({ length: 8 }, () => h("div", { class: "bone bone--row" })));
    try {
      const got = await api(`cases?day=${day}`);
      if (mine !== turn) return;
      queue = got;
    } catch (e) {
      if (mine === turn) $("queue").replaceChildren(broken(e, () => route(true)));
      return;
    }
  }
  $("desk").dataset.view = id ? "case" : "queue";
  drawQueue();
  id ||= wide.matches ? (visible()[0] || queue[0]).id : null;
  if (id && (force || current?.id !== id)) await openCase(id, mine);
  mark();
}

const broken = (e, again) => h("div", { class: "state", role: "alert" }, h("p", {}, e.message), h("button", { type: "button", class: "btn", onclick: again }, "Try again"));

// ---------- the queue ----------
const visible = () => queue.filter((c) => (SHOW[url().show] || SHOW.all)[1](c.status));

function drawQueue() {
  const show = SHOW[url().show] ? url().show : "all";
  $("filter").replaceChildren(...Object.entries(SHOW).map(([k, [name, test]]) =>
    h("button", { type: "button", "aria-pressed": String(k === show), onclick: () => { go({ show: k }); $("filter").querySelector("[aria-pressed=true]").focus(); } },
      `${name} ${queue.filter((c) => test(c.status)).length}`)));
  $("progress").textContent = `${queue.filter((c) => closed(c.status)).length} of ${queue.length} closed`;
  const list = visible();
  const scroll = $("queue").scrollTop;
  $("queue").replaceChildren(list.length
    ? h("ol", { class: "rows" }, list.map((c) => h("li", {}, h("a", { class: "row", href: link({ case: c.id }), "data-id": c.id, onclick: (e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
        e.preventDefault();
        go({ case: c.id }).then(() => { if (!wide.matches) { scrollTo(0, 0); $("case").focus({ preventScroll: true }); } });
      } },
      h("span", { class: "row__place mono" }, String(c.place)),
      h("span", { class: "row__title" }, PATTERN[c.pattern]),
      c.status !== "open" && h("span", { class: `tag tag--${c.status}` }, STATUS[c.status]),
      h("span", { class: "row__sub" }, `${count(c.accounts, "account")}, ${usd(c.usd)}`)))))
    : h("div", { class: "state" }, h("p", {}, { open: "No open cases left for this day.", review: "No cases are in review for this day.", closed: "No cases have been closed for this day yet." }[show]),
        h("button", { type: "button", class: "btn", onclick: () => go({ show: "" }) }, "Show all cases")));
  $("queue").scrollTop = scroll;
  mark();
}

function mark() {
  for (const a of $("queue").querySelectorAll(".row")) {
    if (a.dataset.id === current?.id) a.setAttribute("aria-current", "true");
    else a.removeAttribute("aria-current");
  }
}

// ---------- one case ----------
async function openCase(id, mine) {
  pause();
  $("case").replaceChildren(h("div", { class: "bone bone--head" }), h("div", { class: "bone bone--map" }), h("div", { class: "bone bone--side" }));
  try {
    const c = await api(`cases/${encodeURIComponent(id)}`);
    if (mine !== turn) return;
    c.at = layout(c.accounts.length, c.hub, c.transfers, c.pattern === "loop");
    current = { ...c, upTo: c.transfers.length, picked: null, answer: null };
    drawCase();
  } catch (e) {
    if (mine !== turn) return;
    current = null;
    $("case").replaceChildren(broken(e, () => route(true)));
  }
}

function drawCase() {
  const c = current;
  chart?.stop();
  const first = new Date(c.transfers[0][0] * 60000), last = new Date(c.transfers.at(-1)[0] * 60000);
  const period = SHORT.format(first) === SHORT.format(last) ? SHORT.format(first) : `${SHORT.format(first)} to ${SHORT.format(last)}`;
  const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", {}, value));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Map of ${count(c.accounts.length, "account")} and ${count(c.transfers.length, "payment")}. The same payments are listed in the table below.`);
  $("case").replaceChildren(
    h("header", { class: "case__head" },
      h("div", {},
        h("a", { class: "back", href: link({ case: "" }), onclick: (e) => { e.preventDefault(); go({ case: "" }); } }, "Back to all cases"),
        h("h1", {}, PATTERN[c.pattern]),
        h("p", { class: "case__id" }, h("span", {}, "Case ", h("span", { class: "mono" }, c.id)), h("span", { id: "status" }))),
      h("dl", { class: "facts" }, fact("Accounts", c.accounts.length), fact("Payments", c.transfers.length), fact("Total", usd(c.usd)), fact("Period", period))),
    h("div", { class: "main" },
      h("div", {},
        h("figure", { class: "chart" },
          h("div", { class: "chart__map" }, svg),
          h("div", { class: "time" },
            h("button", { type: "button", class: "btn", id: "play", onclick: play }, "Replay"),
            h("output", { id: "now", for: "upto" }),
            h("input", { type: "range", id: "upto", name: "upto", min: 1, max: c.transfers.length, value: c.upTo, "aria-label": "Show payments up to this one", oninput: (e) => { pause(); c.upTo = Number(e.target.value); drawMap(); } }))),
        h("ul", { class: "legend", id: "legend" })),
      h("section", { class: "pays", id: "pays", "aria-labelledby": "pays-title" })),
    h("div", { class: "side" },
      h("section", { class: "panel panel--decide", id: "decide", "aria-labelledby": "decide-title" }),
      h("div", { class: "side__more" },
        h("section", { class: "panel", "aria-labelledby": "why-title" },
          h("h2", { id: "why-title" }, "Why it was opened"),
          h("p", { class: "small" }, `What the model knew on the evening of ${SHORT.format(new Date(`${c.day}T00:00Z`))}, strongest reason first.`),
          h("ul", { class: "why" }, c.why.for.map((r) => h("li", {}, r.text)))),
        c.why.against.length > 0 && h("section", { class: "panel", "aria-labelledby": "against-title" },
          h("h2", { id: "against-title" }, "What counted against it"),
          h("ul", { class: "why" }, c.why.against.map((r) => h("li", {}, r.text)))),
        h("section", { class: "panel", id: "past", "aria-labelledby": "past-title" }))));
  chart = new Chart(svg, pick);
  drawMap();
  drawDecision();
}

function pick(i) { current.picked = i; drawMap(); }

// ---------- the map, its clock and the payments ----------
function drawMap() {
  const c = current, a = c.answer;
  let { accounts, at } = c, missedPays = [];
  if (a?.ring) {
    // The ring is numbered separately, so match its accounts to the ones on the map.
    const known = new Map(accounts.map((n, i) => [n, i]));
    accounts = [...accounts];
    for (const n of a.ring.accounts) if (!known.has(n)) { known.set(n, accounts.length); accounts.push(n); }
    const to = a.ring.accounts.map((n) => known.get(n));
    missedPays = a.ring.transfers.filter((_, i) => !a.ring.shown[i]).map(([t, s, d, x]) => [t, to[s], to[d], x]);
    at = placeMissed(at, accounts.slice(c.accounts.length).map((_, i) => c.accounts.length + i), missedPays);
  }
  const late = new Set(c.added);
  chart.show({ accounts, at, hub: c.hub, pays: c.transfers, later: late, bad: a && new Set(a.laundering), missedFrom: c.accounts.length, missedPays },
    { upTo: c.upTo, picked: c.picked });
  const moved = c.transfers.slice(0, c.upTo).reduce((s, p) => s + p[3], 0);
  $("now").textContent = `${when(c.transfers[c.upTo - 1][0])}: ${c.upTo} of ${count(c.transfers.length, "payment")}, ${usd(moved)} moved`;
  $("upto").value = c.upTo;

  const key = (cls, text) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", "28"); svg.setAttribute("height", "10"); svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = cls === "depth" ? '<rect class="depth" width="28" height="10" rx="3" style="fill-opacity:.4"/>' : `<g class="edge ${cls}"><path d="M0 5H28" stroke-width="2"/></g>`;
    return h("li", {}, svg, text);
  };
  const missedAny = missedPays.length > 0, seenBad = a?.laundering.length > 0;
  $("legend").replaceChildren(...[
    key("depth", "Deeper where more money passed"),
    !a && late.size > 0 && late.size < c.transfers.length && key("", "Known when the case opened"),
    !a && late.size > 0 && key("edge--later", "Joined the case later"),
    seenBad && key("edge--bad", "Laundering"),
    a && key("edge--quiet", "Ordinary payment"),
    missedAny && key("edge--bad edge--missed", "Part of the ring this case missed"),
  ].filter(Boolean));
  drawPayments(accounts);
}

function drawPayments(accounts) {
  const c = current, p = c.picked, bad = new Set(c.answer?.laundering || []);
  const list = c.transfers.map((t, i) => [i, ...t]).filter(([, , s, d]) => p === null || s === p || d === p);
  const name = (i) => {
    const cut = accounts[i].lastIndexOf("_");
    return h("button", { type: "button", class: "text-btn mono", "aria-pressed": String(i === p), title: `Show only payments of account ${accounts[i].slice(cut + 1)}`, onclick: () => { pick(i === p ? null : i); $("pays").querySelector(".btn, .text-btn")?.focus(); } }, accounts[i].slice(cut + 1));
  };
  const bank = (i) => h("span", { class: "bank" }, ` bank ${accounts[i].slice(0, accounts[i].lastIndexOf("_"))}`);
  const said = [];
  if (p !== null) {
    const out = list.filter(([, , s]) => s === p), into = list.filter(([, , , d]) => d === p);
    if (into.length) said.push(`received ${usd(into.reduce((s, x) => s + x[4], 0))} in ${count(into.length, "payment")}`);
    if (out.length) said.push(`sent ${usd(out.reduce((s, x) => s + x[4], 0))} in ${count(out.length, "payment")}`);
  }
  $("pays").replaceChildren(...[
    h("div", { class: "pays__head" },
      h("h2", { id: "pays-title" }, p === null ? "Payments" : `Account ${accounts[p].split("_").pop()}`),
      p === null ? h("p", { class: "small" }, "Pick an account here or on the map to see only its payments.")
        : h("p", { class: "small" }, said.length ? `In this case it ${said.join(" and ")}.` : "This account is part of the ring, but the case has none of its payments."),
      p !== null && h("button", { type: "button", class: "btn", onclick: () => { pick(null); $("pays").querySelector(".text-btn")?.focus(); } }, "Show all payments")),
    list.length > 0 && h("table", {},
      h("thead", {}, h("tr", {}, ["Time", "From", "To", "Amount"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, list.map(([i, t, s, d, x]) => h("tr", { class: i >= c.upTo && "ahead" },
        h("td", { class: "mono" }, when(t)),
        h("td", {}, name(s), bank(s)),
        h("td", {}, name(d), bank(d), bad.has(i) && h("span", { class: "tag tag--review" }, "Laundering")),
        h("td", {}, usd(x)))))),
  ].filter(Boolean));
}

function pause() {
  clearInterval(timer);
  timer = null;
  if ($("play")) $("play").textContent = "Replay";
}
function play() {
  if (timer) return pause();
  const c = current;
  if (c.upTo >= c.transfers.length) c.upTo = 1;
  drawMap();
  $("play").textContent = "Pause";
  timer = setInterval(() => {
    c.upTo += 1;
    drawMap();
    if (c.upTo >= c.transfers.length) pause();
  }, Math.max(120, Math.min(700, 7000 / c.transfers.length)));
}

// ---------- the decision ----------
function drawDecision() {
  const c = current, done = closed(c.status);
  $("status").replaceChildren(h("span", { class: `tag tag--${c.status}` }, STATUS[c.status]));
  const failed = h("p", { class: "error", role: "alert" });
  const save = async (status) => {
    const buttons = [...$("decide").querySelectorAll("button")];
    failed.textContent = "";
    buttons.forEach((b) => { b.disabled = true; });
    try {
      const got = await api(`cases/${c.id}/decision`, { status, note: $("note")?.value || "" });
      Object.assign(c, got);
      if (!closed(status)) c.answer = null;
      const row = queue.find((q) => q.id === c.id);
      const day = days.find((d) => d.day === c.day);
      if (row) row.status = status;
      if (day && row) day.closed = queue.filter((q) => closed(q.status)).length;
      if (current !== c) return drawQueue();
      drawDecision(); drawMap(); drawQueue();
      $("decide").querySelector("h2").focus();
    } catch (e) {
      failed.textContent = `Not saved. ${e.message}`;
      buttons.forEach((b) => { b.disabled = false; });
    }
  };
  const button = (text, act, kind = "") => h("button", { type: "button", class: `btn ${kind}`, onclick: act }, text);
  const title = (text) => h("h2", { id: "decide-title", tabindex: "-1" }, text);
  if (!done) {
    $("decide").replaceChildren(
      title(c.status === "review" ? "You are reviewing this" : "Your decision"),
      h("form", { onsubmit: (e) => e.preventDefault() },
        h("label", { for: "note" }, "Note (optional)"),
        h("textarea", { id: "note", name: "note", maxlength: 2000, autocomplete: "off" }),
        h("div", { class: "actions" },
          button("Close as suspicious", () => save("reported"), "btn--primary"),
          button("Close, no concern", () => save("cleared")),
          c.status === "open" ? button("Start review", () => save("review")) : button("Put back to open", () => save("open")))),
      failed);
  } else {
    const next = queue.find((q) => q.status === "open" && q.place > c.place) || queue.find((q) => q.status === "open");
    $("decide").replaceChildren(...[
      title(c.status === "reported" ? "Closed as suspicious" : "Closed, no concern"),
      c.answer ? verdict(c) : h("p", { class: "small" }, "This is synthetic data, so the truth is known. A real bank would never get to see it."),
      h("div", { class: "actions" },
        !c.answer && button("Show the truth", async () => {
          try { c.answer = await api(`cases/${c.id}/answer`); if (current === c) { drawDecision(); drawMap(); $("decide").querySelector("h2").focus(); } } catch (e) { failed.textContent = e.message; }
        }, "btn--primary"),
        next && button("Next open case", () => go({ case: next.id }).then(() => scrollTo(0, 0)), c.answer ? "btn--primary" : ""),
        button("Reopen", () => save("open"))),
      failed,
    ].filter(Boolean));
  }
  const past = [...c.history].reverse();
  $("past").hidden = !past.length;
  $("past").replaceChildren(h("h2", { id: "past-title" }, "History"),
    h("ol", { class: "past" }, past.map((x) => h("li", {},
      h("span", {}, { open: "Reopened", review: "Review started", reported: "Closed as suspicious", cleared: "Closed, no concern" }[x.status]),
      h("span", { class: "bank" }, `, ${HERE.format(new Date(x.at))}`),
      x.note && h("p", {}, x.note)))));
}

function verdict(c) {
  const n = c.answer.laundering.length, ring = c.answer.ring, right = (c.status === "reported") === n > 0;
  const say = right ? "You were right." : "You were wrong.";
  if (!n) return h("div", {}, h("p", { class: "share" }, "No laundering here"), h("p", { class: "small" }, `${say} Every payment in this case is ordinary.`));
  if (!ring) return h("div", {}, h("p", { class: "share" }, `${count(n, "laundering payment")}`), h("p", { class: "small" }, `${say} It is not part of a known ring.`));
  return h("div", {},
    h("p", { class: "share" }, `${ring.seen} of ${ring.accounts.length} ring accounts`),
    h("p", { class: "small" }, `${say} ${n} of ${count(c.transfers.length, "payment")} here ${n === 1 ? "is" : "are"} laundering. In this ring, ${KIND[ring.kind] || "money is passed around"}. ${ring.seen === ring.accounts.length ? "The case shows every account in it." : "The map now shows what the case missed."}`));
}

// ---------- start ----------
$("day").addEventListener("change", (e) => go({ day: e.target.value, case: "" }));
const step = (by) => go({ day: days[days.findIndex((d) => d.day === $("day").value) + by].day, case: "" });
$("day-back").addEventListener("click", () => step(-1));
$("day-next").addEventListener("click", () => step(1));
addEventListener("popstate", () => route());
wide.addEventListener("change", () => days.length && route());

async function start() {
  $("queue").replaceChildren(...Array.from({ length: 8 }, () => h("div", { class: "bone bone--row" })));
  try {
    const got = await api("days");
    days = got.days;
    $("about").textContent = `${got.about.set} data, synthetic`;
    $("day").replaceChildren(...days.map((d) => h("option", { value: d.day }, DAY.format(new Date(`${d.day}T00:00Z`)))));
    await route();
  } catch (e) {
    $("queue").replaceChildren(broken(e, start));
  }
}
start();
