// One way to get cases and save decisions, whether or not the desk server is running.
import { SERVER } from "./source.js";

const CLOSED = ["reported", "cleared"];

async function get(path, body) {
  let r;
  try {
    r = await fetch(path, body && { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new Error(SERVER ? "The desk server is not answering. Check that it is still running, then try again." : "The cases did not load. Check your connection, then try again.");
  }
  if (!r.ok) {
    const detail = (await r.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : `That did not load (error ${r.status}).`);
  }
  return r.json();
}

// ---------- with the server ----------
const server = {
  local: false,
  days: () => get("api/days"),
  queue: (day) => get(`api/cases?day=${encodeURIComponent(day)}`),
  one: (id) => get(`api/cases/${encodeURIComponent(id)}`),
  decide: (id, status, note) => get(`api/cases/${encodeURIComponent(id)}/decision`, { status, note }),
  answer: (id) => get(`api/cases/${encodeURIComponent(id)}/answer`),
};

// ---------- without it ----------
const files = new Map();
function file(path) {
  if (!files.has(path)) {
    const wait = get(`data/${path}`);
    files.set(path, wait);
    wait.catch(() => files.delete(path)); // so that trying again really tries again
  }
  return files.get(path);
}

let box = null; // the name decisions are kept under: it changes when the cases change
function decisions() {
  let all;
  try { all = JSON.parse(localStorage.getItem(box)); } catch { /* unreadable or not allowed: start empty */ }
  return all && typeof all === "object" && !Array.isArray(all) ? all : {};
}
const past = (id) => { const h = decisions()[id]; return Array.isArray(h) ? h : []; };
const status = (id) => past(id).at(-1)?.status || "open";

async function listed() {
  const got = await file("days.json");
  box = `undertow ${got.about.export}`;
  return got;
}
async function dayOf(id) {
  const day = (await listed()).days.find((d) => d.cases.some((c) => c.id === id));
  if (!day) throw new Error(`There is no case ${id}.`);
  return day.day;
}

const alone = {
  local: true,
  async days() {
    const { about, days } = await listed();
    return { about, days: days.map((d) => ({ day: d.day, cases: d.cases.length, closed: d.cases.filter((c) => CLOSED.includes(status(c.id))).length })) };
  },
  async queue(day) {
    return (await listed()).days.find((d) => d.day === day).cases.map((c) => ({ ...c, status: status(c.id) }));
  },
  async one(id) {
    const all = await file(`${await dayOf(id)}.json`);
    return { ...structuredClone(all[id]), status: status(id), history: past(id) };
  },
  async decide(id, to, note) {
    await dayOf(id);
    const all = decisions();
    all[id] = [...past(id), { id, status: to, note: note.trim(), at: new Date().toISOString() }];
    try { localStorage.setItem(box, JSON.stringify(all)); } catch {
      throw new Error("This browser does not allow the page to keep decisions. A normal window, not a private one, usually does.");
    }
    return { status: to, history: all[id] };
  },
  async answer(id) {
    if (!past(id).some((h) => CLOSED.includes(h.status))) throw new Error("Close the case first, then the answer is shown.");
    return structuredClone((await file(`answers/${await dayOf(id)}.json`))[id]);
  },
  decided: () => Object.keys(decisions()).length,
  clear: () => localStorage.removeItem(box),
};

export const store = SERVER ? server : alone;
