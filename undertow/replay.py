"""Replay the days one at a time. Each evening's cases use only transfers seen by then."""

from dataclasses import replace

import numpy as np

from . import cases, grow, rules

DAY = cases.DAY


def _until(t, a, b):
    """The transfers from row a up to row b. They are in time order, so this is a slice."""
    cut = {f: getattr(t, f)[a:b] for f in ("ts", "src", "dst", "usd", "laundering", "ring")}
    return replace(t, **cut)


def days(t, cfg):
    """Yield (day, every case that could be opened that evening), before any ranking."""
    # A loop becomes visible on the day it closes.
    loops, t.notes["loop searches cut short"] = rules.cycles(t, cfg["cycle"])
    loops_on = {}
    for h in loops:
        loops_on.setdefault(int(t.ts[h.rows[-1]] // DAY), []).append(h)

    for day in range(int(t.ts[0] // DAY), int(t.ts[-1] // DAY) + 1):
        today, end = np.searchsorted(t.ts, [day * DAY, (day + 1) * DAY])
        hits = list(loops_on.get(day, []))
        for name, rule in (("fan_in", rules.fan_in), ("fan_out", rules.fan_out)):
            start = np.searchsorted(t.ts, (day + 1) * DAY - round(cfg[name]["window_hours"] * 60))
            for h in rule(_until(t, start, end), cfg[name]):
                rows = h.rows + start
                if rows[-1] >= today:  # something new happened, so it is worth raising today
                    hits.append(rules.Hit(name, rows))
        found = cases.build(t, hits, cfg["cases"]["merge_overlap"])
        yield day, [replace(c, day=day) for c in found]


class Desk:
    """The investigators. Each evening their open cases grow, then they open the best new ones.

    A new case is skipped if it is too big to read, or if open cases already show most of it.
    """

    def __init__(self, t, cfg, ledger=None):
        self.t, self.cfg = t, cfg
        self.ledger = ledger or grow.Ledger(t)
        self.opened, self.seen = [], set()

    def _extend(self, case, day):
        t = self.t
        rows = grow.extend(self.ledger, case.rules, case.rows, day, self.cfg["grow"],
                           self.cfg["cases"]["max_transfers"])
        self.seen.update(rows.tolist())
        return replace(case, rows=rows, accounts=np.unique(np.concatenate([t.src[rows], t.dst[rows]])),
                       usd=float(t.usd[rows].sum()))

    def evening(self, day, found, scores):
        """Returns the positions in `found` of the cases it opened, best first."""
        cfg, chosen = self.cfg["cases"], []
        self.opened = [self._extend(c, day) for c in self.opened]
        room = cfg["per_day"]
        for i in np.argsort(-np.asarray(scores, float), kind="stable"):
            if room == 0:
                break
            rows = found[i].rows.tolist()
            if len(rows) > cfg["max_transfers"]:
                continue
            if sum(r in self.seen for r in rows) >= cfg["merge_overlap"] * len(rows):
                continue
            self.opened.append(self._extend(found[i], day))
            chosen.append(int(i))
            room -= 1
        return chosen
