// The front page: one live case, the results, three examples and five cases to judge.
import { Chart, layout } from "./chart.js";
import { $, KIND, count, h, picture, replayer, svg, usd, when } from "./common.js";

const press = (box, chosen) => box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === chosen)));
const ready = (c) => Object.assign(c, { at: layout(c.accounts.length, c.hub, c.transfers, c.pattern === "loop"), upTo: c.transfers.length, playing: false });
const link = (c) => `desk.html?${new URLSearchParams({ day: c.day, case: c.id })}`;
const still = matchMedia("(prefers-reduced-motion: reduce)");

// ---------- the live case at the top ----------
function hero(c) {
  const map = svg(`Map of a real case. It shows ${c.answer.ring.seen} of the ${c.answer.ring.accounts.length} accounts in the ring.`);
  map.setAttribute("role", "img");
  $("hero-map").replaceChildren(map);
  const chart = new Chart(map), [mine, whole] = $("hero-switch").children;
  let ring = false;
  const draw = () => {
    chart.show(picture(c, ring && c.answer), { upTo: c.upTo, flow: c.playing });
    const moved = c.transfers.slice(0, c.upTo).reduce((s, p) => s + p[3], 0);
    $("hero-now").textContent = `${when(c.transfers[c.upTo - 1][0])}, ${usd(moved)} moved`;
    $("hero-say").replaceChildren(...(ring
      ? [h("b", {}, `${c.answer.ring.accounts.length - c.answer.ring.seen} accounts`), " were missed. Dashed lines show them."]
      : [h("b", {}, `${c.answer.ring.seen} of ${c.answer.ring.accounts.length}`), " accounts in this ring are here."]));
  };
  const film = replayer(c, draw, $("hero-play"));
  const turn = (to) => { ring = to; press($("hero-switch"), to ? whole : mine); film.pause(); c.upTo = c.transfers.length; draw(); };
  mine.onclick = () => turn(false);
  whole.onclick = () => turn(true);
  $("hero-play").onclick = film.toggle;
  draw();
  if (!still.matches) film.toggle();
}

// ---------- the results, copied from docs/results/step5_LI-Medium.txt (a test compares them) ----------
const RESULTS = {
  50: [["Largest amounts first", 5.9, 3.7, 8.2], ["Hand-written red flags", 14.9, 11.7, 18.3], ["Undertow's model", 37.3, 32.8, 41.8]],
  140: [["Largest amounts first", 6.7, 4.4, 9.1], ["Hand-written red flags", 19.9, 16.2, 23.7], ["Undertow's model", 40.5, 36.0, 45.0]],
};
function results(n) {
  $("bars").replaceChildren(...RESULTS[n].map(([name, share, low, high], i) => {
    const bar = h("div", { class: `bar bar--${i}` }, h("strong", {}, `${share.toFixed(1)}%`));
    bar.style.setProperty("--share", share / 45);
    return h("li", {}, bar, h("p", {}, name), h("p", { class: "small" }, `95% range ${low.toFixed(1)} to ${high.toFixed(1)}%`));
  }));
}

// ---------- three examples ----------
const SHAPES = {
  fan_in: ["Many pay one", "Small streams collect in a single account."],
  fan_out: ["One pays many", "A large sum is split up to look ordinary."],
  loop: ["Round in a circle", "Money leaves, travels and comes back home."],
};
function shapes(list) {
  const cards = list.map((c) => {
    const map = svg("");
    map.setAttribute("role", "img");
    map.setAttribute("aria-label", `Map of ${count(c.transfers.length, "payment")} between ${c.accounts.length} accounts`);
    const [name, text] = SHAPES[c.pattern];
    return [h("article", { class: `shape shape--${c.pattern}` },
      h("h3", {}, name), h("p", {}, text), h("div", { class: "shape__map" }, map),
      h("p", { class: "shape__foot" }, h("span", {}, `${usd(c.usd)} through ${c.accounts.length} accounts`),
        h("a", { class: "btn btn--quiet", href: link(c), "aria-label": `Open the case: ${name}` }, "Open this case"))), map, c];
  });
  $("shape-cards").replaceChildren(...cards.map(([card]) => card));
  for (const [, map, c] of cards) new Chart(map).show(picture(c), { upTo: c.transfers.length, plain: true });
}

// ---------- five cases to judge ----------
function quiz(list) {
  const calls = [];
  let chart = null;
  const show = (k, focus) => {
    chart?.stop();
    if (k === list.length) return end();
    const c = list[k], map = svg(`Map of ${count(c.transfers.length, "payment")} between ${c.accounts.length} accounts`);
    map.setAttribute("role", "img");
    const side = h("div", { class: "quiz__side" });
    $("quiz").replaceChildren(h("div", { class: "quiz__map" }, map), side);
    chart = new Chart(map);
    chart.show(picture(c), { upTo: c.transfers.length });
    const title = (text) => h("h3", { tabindex: "-1" }, text);
    const answer = (dirty) => {
      const bad = c.answer.laundering.length, right = dirty === bad > 0, ring = c.answer.ring;
      calls.push(right);
      chart.show(picture(c, c.answer), { upTo: c.transfers.length });
      const next = h("button", { type: "button", class: "btn btn--light", onclick: () => show(k + 1, true) }, k + 1 < list.length ? "Next case" : "See your score");
      side.replaceChildren(
        title(right ? "You got it" : "Not this time"),
        h("p", {}, bad ? `This is laundering: ${KIND[ring.kind]}. The case shows ${ring.seen} of the ring's ${ring.accounts.length} accounts.` : "A false alarm. Every payment here is ordinary, but the pattern fooled the model."),
        h("div", { class: "quiz__act" }, next, h("a", { class: "btn btn--ghost", href: link(c) }, "Open it in the desk")),
        dots(k + 1));
      side.querySelector("h3").focus({ preventScroll: true });
    };
    side.replaceChildren(
      title(`Case ${k + 1} of ${list.length}`),
      h("p", {}, "Why the model opened it:"),
      h("ul", {}, c.why.for.map((r) => h("li", {}, r.text))),
      h("div", { class: "quiz__act" },
        h("button", { type: "button", class: "btn btn--signal", onclick: () => answer(true) }, "Laundering"),
        h("button", { type: "button", class: "btn btn--light", onclick: () => answer(false) }, "Ordinary")),
      dots(k));
    if (focus) side.querySelector("h3").focus({ preventScroll: true });
  };
  const dots = (k) => h("p", { class: "quiz__score" }, k ? `${calls.filter(Boolean).length} right out of ${k}` : "These five were picked by hand.");
  const end = () => {
    const dirty = list.filter((c) => c.answer.laundering.length).length;
    $("quiz").replaceChildren(h("div", { class: "quiz__end" },
      h("h3", { tabindex: "-1" }, `${calls.filter(Boolean).length} of ${list.length}`),
      h("p", {}, `The model opened all ${list.length}, and only ${dirty} were laundering. That is why a person has to look.`),
      h("div", { class: "quiz__act" },
        h("a", { class: "btn btn--light", href: "desk.html" }, "Work through more cases"),
        h("button", { type: "button", class: "btn btn--ghost", onclick: () => { calls.length = 0; show(0, true); } }, "Play again"))));
    $("quiz").querySelector("h3").focus({ preventScroll: true });
  };
  show(0);
}

// ---------- start ----------
$("load").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { press($("load"), b); results(b.dataset.n); } });
results(50);

async function start() {
  try {
    const r = await fetch("data/home.json");
    if (!r.ok) throw new Error(String(r.status));
    const got = await r.json(), pick = (ids) => ids.map((i) => ready(structuredClone(got.cases[i])));
    hero(pick([got.hero])[0]);
    shapes(pick(got.shapes));
    quiz(pick(got.quiz));
  } catch (e) {
    console.error(e);
    for (const id of ["hero-map", "shape-cards", "quiz"]) {
      $(id).replaceChildren(h("div", { class: "state", role: "alert" }, h("p", {}, "The example cases did not load."), h("button", { type: "button", class: "btn btn--quiet", onclick: start }, "Try again")));
    }
  }
}
start();
