"""Let an open case follow the money: more transfers at its hub, and the account next door.

Everything here is limited to transfers seen by the evening it runs.
"""

import numpy as np

from .cases import DAY


class Ledger:
    """Quick lookup of one account's payments, in time order."""

    def __init__(self, t):
        self.t = t
        self.out = self._index(t.src)
        self.into = self._index(t.dst)

    def _index(self, side):
        order = np.argsort(side, kind="stable")  # stable keeps time order within an account
        return order, np.searchsorted(side[order], np.arange(len(self.t.accounts) + 1))

    def rows(self, index, account, start, stop):
        """This account's transfers with start <= time < stop."""
        order, first = index
        mine = order[first[account]:first[account + 1]]
        a, b = np.searchsorted(self.t.ts[mine], [start, stop])
        return mine[a:b]


def hub_of(t, rows):
    ids, times = np.unique(np.concatenate([t.src[rows], t.dst[rows]]), return_counts=True)
    return int(ids[times.argmax()])


def extend(ledger, rules, rows, day, cfg, limit):
    """The case's transfers after one more evening of following the money. Loops are already whole."""
    if "cycle" in rules:
        return rows
    t = ledger.t
    hub = hub_of(t, rows)
    now = (day + 1) * DAY
    start = int(t.ts[rows[0]])
    stop = min(now, int(t.ts[rows[0]]) + round(cfg["follow_hours"] * 60))
    parts = [rows]
    if cfg["follow_hours"]:
        if "fan_out" in rules or cfg["both_ways"]:
            parts.append(ledger.rows(ledger.out, hub, start, stop))
        if "fan_in" in rules or cfg["both_ways"]:
            parts.append(ledger.rows(ledger.into, hub, start, stop))
    if cfg["next_door"]:
        parts += _next_door(ledger, rules, rows, hub, start, now, cfg)
    grown = np.unique(np.concatenate(parts))
    return grown if len(grown) <= limit else rows


def _next_door(ledger, rules, rows, hub, start, now, cfg):
    """Find an account that collects from, or supplied, several of the case's partners."""
    t = ledger.t
    span = round(cfg["next_door_hours"] * 60)
    found = []
    # Money the hub paid out, collected afterwards. Then money the hub received, supplied beforehand.
    for rule, near, far, index, a, b in (
            ("fan_out", t.dst, t.dst, ledger.out, start, min(now, start + span)),
            ("fan_in", t.src, t.src, ledger.into, max(0, start - span), int(t.ts[rows[-1]]) + 1)):
        if rule not in rules:
            continue
        partners = np.unique(near[rows])
        near_rows = [ledger.rows(index, p, a, b) for p in partners[partners != hub]]
        near_rows = np.concatenate(near_rows) if near_rows else np.empty(0, np.int64)
        near_rows = near_rows[t.usd[near_rows] >= cfg["next_door_min_usd"]]
        other = far[near_rows]
        partner = (t.src if rule == "fan_out" else t.dst)[near_rows]
        pairs = np.unique(np.stack([other, partner]), axis=1)
        who, times = np.unique(pairs[0], return_counts=True)
        keep = who[(times >= cfg["next_door"]) & (who != hub)]
        found.append(near_rows[np.isin(other, keep)])
    return found
