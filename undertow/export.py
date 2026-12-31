"""Run the desk on one dataset and save its cases for the case screen.

python -m undertow.export LI-Medium

The answers go in their own table, so the screen can show a case without giving them away.
"""

import argparse
import hashlib
import json
import sqlite3
import tomllib
from pathlib import Path

import numpy as np

from . import data, grow, rank, reasons, replay
from .cases import DAY

SCHEMA = """
CREATE TABLE cases (id TEXT PRIMARY KEY, day TEXT, place INTEGER, pattern TEXT, hub TEXT, accounts INTEGER,
                    transfers INTEGER, usd REAL, body TEXT);
CREATE TABLE answers (id TEXT PRIMARY KEY, body TEXT);
CREATE TABLE about (body TEXT);
"""


def transfers(t, rows, index):
    """[minute, sender, receiver, dollars] for each transfer, with accounts as positions in a list."""
    return [[int(t.ts[r]), index[int(t.src[r])], index[int(t.dst[r])], round(float(t.usd[r]), 2)]
            for r in rows]


def names(t, ids):
    return [str(t.accounts[i]) for i in ids]


def pattern_of(rules):
    return "loop" if "cycle" in rules else "both" if len(rules) > 1 else rules[0]


def answer(t, case, ring_rows):
    """What was really going on: which transfers were laundering, and what the case failed to show."""
    rings = t.ring[case.rows]
    found, counts = np.unique(rings[rings >= 0], return_counts=True)
    body = {"laundering": np.flatnonzero(t.laundering[case.rows]).tolist(), "ring": None}
    if len(found):
        ring = int(found[counts.argmax()])
        rows = ring_rows[ring]
        shown = np.isin(rows, case.rows)
        ids = np.unique(np.concatenate([t.src[rows], t.dst[rows]]))
        seen = np.unique(np.concatenate([t.src[rows[shown]], t.dst[rows[shown]]]))
        index = {int(a): i for i, a in enumerate(ids)}
        body["ring"] = {"kind": t.ring_kinds[ring], "accounts": names(t, ids), "seen": len(seen),
                        "transfers": transfers(t, rows, index), "shown": shown.tolist()}
    return body


def main():
    ap = argparse.ArgumentParser(prog="undertow.export")
    ap.add_argument("set")
    ap.add_argument("--out", default="data/cases.db")
    a = ap.parse_args()
    cfg = tomllib.loads(Path("config.toml").read_text(encoding="utf-8"))
    raw = f"data/raw/{a.set}"
    t = data.load(f"{raw}_Trans.csv", f"{raw}_Patterns.txt", data.last_day(a.set, cfg))
    rank.warn_if_seen(a.set, cfg)
    print(f"{len(t):,} transfers loaded", flush=True)
    models = rank.models(cfg["cases"]["model"])
    desk, first, counts = replay.Desk(t, cfg), [], []
    for day, found in replay.days(t, cfg):
        chosen = desk.evening(day, found, rank.score_day(t, day, found, cfg))
        picked = [found[i] for i in chosen]
        if picked:
            why = reasons.explain(models, t, day, picked)
            first += [(day, i + 1, c, w) for i, (c, w) in enumerate(zip(picked, why, strict=True))]
        date = np.datetime64(int(day), "D")
        counts.append({"day": str(date), "payments": int((t.ts // DAY == day).sum()), "possible": len(found)})
        print(f"{date}: {len(found):,} possible cases, {len(picked)} opened", flush=True)
    save(Path(a.out), a.set, t, first, desk.opened, counts, rank.seen_in_training(a.set, cfg))
    print(f"{len(first)} cases saved to {a.out}")


def save(out, name, t, first, opened, counts=(), trained=False):
    listed = np.flatnonzero(t.ring >= 0)
    ring_rows = {int(r): listed[t.ring[listed] == r] for r in np.unique(t.ring[listed])}
    out.parent.mkdir(parents=True, exist_ok=True)
    fresh = out.with_suffix(".new")
    fresh.unlink(missing_ok=True)
    db = sqlite3.connect(fresh)
    db.executescript(SCHEMA)
    print_of = hashlib.sha256(name.encode())  # changes when the cases change, so old decisions cannot stick
    for (day, place, at_opening, why), case in zip(first, opened, strict=True):
        date = np.datetime64(int(day), "D")
        key = f"{str(date)[5:7]}{str(date)[8:10]}-{place:02d}"
        hub = grow.hub_of(t, at_opening.rows)
        ids = np.unique(np.concatenate([t.src[case.rows], t.dst[case.rows]]))
        index = {int(x): i for i, x in enumerate(ids)}
        body = {"accounts": names(t, ids), "hub": index[hub], "transfers": transfers(t, case.rows, index),
                # Transfers that arrived, or were linked, only after the case was opened.
                "added": np.flatnonzero(~np.isin(case.rows, at_opening.rows)).tolist(), "why": why}
        db.execute("INSERT INTO cases VALUES (?,?,?,?,?,?,?,?,?)", (
            key, str(date), place, pattern_of(case.rules), str(t.accounts[hub]), len(ids), len(case.rows),
            float(t.usd[case.rows].sum()), json.dumps(body)))
        print_of.update(f"{key} {body['accounts']} {body['transfers']}".encode())
        db.execute("INSERT INTO answers VALUES (?,?)", (key, json.dumps(answer(t, case, ring_rows))))
    db.execute("INSERT INTO about VALUES (?)", (json.dumps(
        {"set": name, "transfers": len(t), "accounts": len(t.accounts), "trained": trained,
         "export": print_of.hexdigest()[:16], "days": list(counts)}),))
    db.commit()
    db.close()
    fresh.replace(out)


if __name__ == "__main__":
    main()
