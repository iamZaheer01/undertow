"""The three pattern rules. Each returns hits: a named list of transfers.

A hit is a reason to look closer, not proof of anything.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
from numba import njit


@dataclass
class Hit:
    rule: str
    rows: np.ndarray  # positions in Transfers, ascending


@njit(cache=True)
def _fan_runs(hub, other, ts, window, need, n_accounts):
    """Slide a time window along each hub's transfers and count the distinct partners in it.

    Inputs are sorted by hub, then time. Qualifying windows that share a transfer become one run.
    """
    seen = np.zeros(n_accounts, np.int32)
    runs = []
    j = distinct = 0
    start = end = -1
    for i in range(len(hub)):
        while hub[j] != hub[i] or ts[i] - ts[j] > window:
            seen[other[j]] -= 1
            distinct -= seen[other[j]] == 0
            j += 1
        distinct += seen[other[i]] == 0
        seen[other[i]] += 1
        if distinct >= need:
            if j <= end:
                end = i
            else:
                if end >= 0:
                    runs.append((start, end))
                start, end = j, i
    if end >= 0:
        runs.append((start, end))
    return runs


def _fan(t, name, hub, other, cfg):
    if len(t) == 0:
        return []
    order = np.lexsort((t.ts, hub))
    runs = _fan_runs(hub[order], other[order], t.ts[order], round(cfg["window_hours"] * 60),
                     cfg["min_accounts"], len(t.accounts))
    return [Hit(name, np.sort(order[a:b + 1])) for a, b in runs]


def fan_in(t, cfg):
    return _fan(t, "fan_in", t.dst, t.src, cfg)


def fan_out(t, cfg):
    return _fan(t, "fan_out", t.src, t.dst, cfg)


@njit(cache=True, nogil=True)
def _cycles(starts, src, dst, ts, usd, first, window, min_hops, max_hops, tol, max_steps):
    """Follow the money forward in time from each start until it returns to its sender.

    Transfers are sorted by sender then time, so account a's payments are first[a]:first[a + 1].
    Times strictly increase along a loop, so each loop is found once, from its first transfer.
    """
    found, sizes = [], []
    gave_up = 0
    path = np.empty(max_hops, np.int64)  # the transfers followed so far
    nxt = np.empty(max_hops, np.int64)   # the next payment to try after each of them
    for s in starts:
        home, amount, deadline = src[s], usd[s], ts[s] + window
        path[0], depth, steps, arrived = s, 1, 0, True
        while depth > 0:
            last = path[depth - 1]
            stop = first[dst[last] + 1]
            if arrived:  # skip to the first payment later than the one that brought us here
                lo, hi = first[dst[last]], stop
                while lo < hi:
                    mid = (lo + hi) // 2
                    if ts[mid] <= ts[last]:
                        lo = mid + 1
                    else:
                        hi = mid
                nxt[depth - 1] = lo
                arrived = False
            e = nxt[depth - 1]
            if e >= stop or ts[e] > deadline:
                depth -= 1
                continue
            nxt[depth - 1] += 1
            steps += 1
            if steps > max_steps:
                gave_up += 1
                break
            if abs(usd[e] - amount) > tol * amount:
                continue
            if dst[e] == home:
                if depth + 1 >= min_hops:
                    for d in range(depth):
                        found.append(path[d])
                    found.append(e)
                    sizes.append(depth + 1)
                continue
            if depth + 1 >= max_hops:
                continue
            repeat = False
            for d in range(depth):
                if dst[path[d]] == dst[e]:
                    repeat = True
                    break
            if not repeat:
                path[depth] = e
                depth += 1
                arrived = True
    return found, sizes, gave_up


def cycles(t, cfg, starts=None):
    """Returns (hits, number of starting transfers whose search was cut short).

    `starts` limits which transfers a loop may begin with. The default is all of them.
    """
    if len(t) == 0:
        return [], 0
    order = np.lexsort((t.ts, t.src))
    src, dst, ts, usd = t.src[order], t.dst[order], t.ts[order], t.usd[order]
    first = np.searchsorted(src, np.arange(len(t.accounts) + 1))
    if starts is None:
        begin = np.arange(len(t))
    else:
        begin = np.flatnonzero(np.isin(order, starts))
    # Small chunks keep the cores evenly busy. Two are left free for everything else.
    chunks = np.array_split(begin, max(1, len(begin) // 20000))

    def search(chunk):
        return _cycles(chunk, src, dst, ts, usd, first, round(cfg["window_hours"] * 60), cfg["min_hops"],
                       cfg["max_hops"], cfg["amount_tolerance"], cfg["max_steps_per_start"])

    hits, gave_up = [], 0
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 1) - 2)) as pool:
        for found, sizes, cut in pool.map(search, chunks):
            gave_up += cut
            if sizes:
                parts = np.split(order[np.array(found)], np.cumsum(sizes)[:-1])
                hits += [Hit("cycle", p) for p in parts]
    return hits, gave_up
