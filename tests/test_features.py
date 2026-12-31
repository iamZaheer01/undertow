from dataclasses import replace

import numpy as np
import pytest

from undertow import data, features, learn, replay, signals, toy
from undertow.cases import DAY

from test_replay import CFG  # isort: skip


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    files = toy.write(tmp_path_factory.mktemp("toy"), n_accounts=800, n_transfers=6000, seed=4)
    t = data.load(*files, "2022-09-10")
    return files, t, dict(replay.days(t, CFG))


def test_agrees_with_the_slow_one_at_a_time_version(world):
    _, t, by_day = world
    same = ["fan_in", "fan_out", "transfers", "partners", "once_each", "usd_spread", "days"]
    assert sum(map(len, by_day.values())) > 50
    for day, found in by_day.items():
        x, slow = features.table(t, day, found), signals.describe(t, day, found)
        assert np.isfinite(x).all() and len(x) == len(found)
        for name in same:
            assert x[:, features.NAMES.index(name)] == pytest.approx([s[name] for s in slow]), name


def test_the_future_and_the_answers_change_nothing(world):
    files, t, by_day = world
    day = min(by_day) + 4
    before = features.table(t, day, by_day[day])
    lied = replace(t, laundering=~t.laundering, ring=np.zeros_like(t.ring), ach=~t.ach)
    assert np.array_equal(before, features.table(lied, day, by_day[day]))
    early = data.load(*files, "2022-09-05")
    again = features.table(early, day, dict(replay.days(early, CFG))[day])
    assert np.sort(before, 0) == pytest.approx(np.sort(again, 0))
    assert early.ts.max() // DAY == day


def test_targets_are_the_share_of_the_ring_shown(world):
    _, t, by_day = world
    for found in by_day.values():
        for case, y in zip(found, learn.targets(t, found), strict=True):
            best = 0.0
            for ring in range(len(t.ring_kinds)):
                all_rows = np.flatnonzero(t.ring == ring)
                mine = np.intersect1d(all_rows, case.rows)
                if len(mine) >= 2:
                    size = len(np.union1d(t.src[all_rows], t.dst[all_rows]))
                    best = max(best, len(np.union1d(t.src[mine], t.dst[mine])) / size)
            assert y == pytest.approx(best)


def test_training_twice_gives_the_same_model(world):
    _, t, _ = world
    x, y = learn.examples(t, CFG)
    a, b = learn.train(x, y), learn.train(x, y)
    assert np.array_equal(a[0].predict(x), b[0].predict(x)) and y.max() > 0.5
