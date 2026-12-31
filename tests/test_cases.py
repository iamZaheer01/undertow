import numpy as np
from helpers import transfers

from undertow.cases import DAY, build
from undertow.rules import Hit
from undertow.score import ring_results, summary


def hit(rule, *rows):
    return Hit(rule, np.array(rows))


def test_hits_merge_only_when_they_mostly_overlap():
    t = transfers([(i, i, i + 1, 10) for i in range(12)])
    hits = [hit("fan_in", 0, 1, 2, 3), hit("fan_out", 3, 4, 5, 6), hit("cycle", 4, 5, 6)]
    got = sorted((c.rows.tolist(), c.rules) for c in build(t, hits, 0.5))
    assert got == [([0, 1, 2, 3], ("fan_in",)), ([3, 4, 5, 6], ("cycle", "fan_out"))]


def test_merging_matches_slow_version():
    rng = np.random.default_rng(3)
    t = transfers([(i, i, i + 1, 10) for i in range(30)])
    for _ in range(100):
        hits = [hit("cycle", *np.sort(rng.choice(30, rng.integers(1, 8), replace=False))) for _ in range(8)]
        groups = [{i} for i in range(8)]
        for i in range(8):
            for j in range(i):
                x, y = set(hits[i].rows.tolist()), set(hits[j].rows.tolist())
                if x & y and len(x & y) >= 0.5 * min(len(x), len(y)):
                    a, b = (next(g for g in groups if k in g) for k in (i, j))
                    if a is not b:
                        groups.remove(b)
                        a |= b
        want = sorted(sorted({int(r) for i in g for r in hits[i].rows}) for g in groups)
        assert sorted(c.rows.tolist() for c in build(t, hits, 0.5)) == want


def test_ring_completeness_by_hand():
    # Ring 0 pays 0,1,2,3 -> 9 (five accounts). Transfer 4 is ordinary. Ring 1 is never seen.
    rows = [(0, 0, 9, 1), (1, 1, 9, 1), (2, 2, 9, 1), (3, 3, 9, 1), (4, 3, 8, 1), (5, 5, 6, 1), (6, 6, 5, 1)]
    t = transfers(rows, rings=[0, 0, 0, 0, -1, 1, 1], kinds=["fan-in", "cycle"])
    opened = build(t, [hit("fan_in", 0, 1), hit("fan_in", 2, 4)], 0.5)
    first, second = ring_results(t, opened)
    assert (first.size, first.best_case, first.focus, first.anywhere) == (5, 3 / 5, 1.0, 4 / 5)
    assert (second.best_case, second.focus, second.anywhere) == (0, 0, 0)
    s = summary(t, opened)
    assert (s["transfers to read"], s["of those, laundering"], s["laundering in the data"]) == (4, 3, 6)


def test_brushing_past_a_ring_account_is_not_seeing_the_ring():
    t = transfers([(0, 0, 9, 1), (1, 1, 9, 1), (2, 0, 7, 1)], rings=[0, 0, -1], kinds=["fan-in"])
    assert ring_results(t, build(t, [hit("fan_out", 2)], 0.5))[0].anywhere == 0


def test_nothing_opened():
    t = transfers([(0, 0, 9, 1), (1, 1, 9, 1)], rings=[0, 0], kinds=["fan-in"])
    assert ring_results(t, [])[0].best_case == 0 and summary(t, [])["cases opened"] == 0


def test_rings_can_be_limited_to_some_days():
    t = transfers([(0, 0, 9, 1), (1, 1, 9, 1), (5, 2, 3, 1), (DAY, 3, 2, 1)],
                  rings=[0, 0, 1, 1], kinds=["a", "b"])
    assert [r.kind for r in ring_results(t, [], (0, 0))] == ["a"]
    assert [r.kind for r in ring_results(t, [], (1, 1))] == ["b"]
