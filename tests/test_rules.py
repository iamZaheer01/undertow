"""Check the fast rules against slow versions that are simple enough to trust by reading."""

from itertools import combinations

import numpy as np
import pytest
from helpers import random_world, transfers

from undertow.rules import cycles, fan_in, fan_out


def slow_fan(t, hub, other, window, need):
    """Every transfer that sits in some time window holding enough distinct partners."""
    marked = set()
    for h in set(hub.tolist()):
        rows = np.flatnonzero(hub == h)
        for start in rows:
            inside = [r for r in rows if 0 <= t.ts[r] - t.ts[start] <= window]
            if len({int(other[r]) for r in inside}) >= need:
                marked |= {int(r) for r in inside}
    return marked


def slow_cycles(t, window, lo, hi, tol):
    """Try every group of transfers, in time order, and keep those that form a loop."""
    a, b, ts, usd = (x.tolist() for x in (t.src, t.dst, t.ts, t.usd))
    out = set()
    for k in range(lo, hi + 1):
        for rows in combinations(range(len(t)), k):
            steps = list(zip(rows, rows[1:], strict=False))
            if (b[rows[-1]] == a[rows[0]] and all(b[i] == a[j] and ts[i] < ts[j] for i, j in steps)
                    and ts[rows[-1]] - ts[rows[0]] <= window and len({a[i] for i in rows}) == k
                    and all(abs(usd[i] - usd[rows[0]]) <= tol * usd[rows[0]] for i in rows)):
                out.add(rows)
    return out


@pytest.mark.parametrize("seed", range(150))
def test_fans_match_slow_version(seed):
    rng = np.random.default_rng(seed)
    t = random_world(rng, int(rng.integers(4, 12)), 80, 600)  # many equal times on purpose
    window, need = int(rng.integers(20, 200)), int(rng.integers(2, 5))
    cfg = {"window_hours": window / 60, "min_accounts": need}
    for rule, hub, other in ((fan_in, t.dst, t.src), (fan_out, t.src, t.dst)):
        hits = rule(t, cfg)
        rows = [int(r) for h in hits for r in h.rows]
        assert len(rows) == len(set(rows)), "runs must not overlap"
        assert set(rows) == slow_fan(t, hub, other, window, need)
        assert all(len(set(hub[h.rows].tolist())) == 1 for h in hits)


@pytest.mark.parametrize("seed", range(80))
def test_cycles_match_slow_version(seed):
    rng = np.random.default_rng(seed)
    t = random_world(rng, 5, 22, 60)
    window, lo = int(rng.integers(15, 60)), int(rng.integers(2, 4))
    cfg = {"window_hours": window / 60, "min_hops": lo, "max_hops": 5, "amount_tolerance": 0.2,
           "max_steps_per_start": 10**6}
    hits, gave_up = cycles(t, cfg)
    got = [tuple(int(r) for r in h.rows) for h in hits]
    assert gave_up == 0 and len(got) == len(set(got))
    assert set(got) == slow_cycles(t, window, lo, 5, 0.2)


CYCLE = {"window_hours": 10, "min_hops": 3, "max_hops": 5, "amount_tolerance": 0.2,
         "max_steps_per_start": 1000}


def test_loop_out_of_time_order_is_not_a_loop():
    assert len(cycles(transfers([(0, 0, 1, 100), (1, 1, 2, 100), (2, 2, 0, 100)]), CYCLE)[0]) == 1
    assert cycles(transfers([(0, 1, 2, 100), (1, 0, 1, 100), (2, 2, 0, 100)]), CYCLE)[0] == []


def test_cut_short_searches_are_counted():
    t = random_world(np.random.default_rng(0), 5, 60, 60)
    assert cycles(t, CYCLE | {"max_steps_per_start": 2})[1] > 0
