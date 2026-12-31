import tomllib
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from helpers import transfers

from undertow import data, rank, replay, rules, signals, toy
from undertow.cases import DAY, build
from undertow.rules import Hit

CFG = tomllib.loads((Path(__file__).parent.parent / "config.toml").read_text())
CFG["cases"]["ranking"] = "flags_usd"  # these tests do not depend on a trained model
LIMITS = {**CFG, "cases": {"per_day": 1, "max_transfers": 3, "merge_overlap": 0.5},
          "grow": {**CFG["grow"], "follow_hours": 0, "next_door": 0}}


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    return toy.write(tmp_path_factory.mktemp("toy"), n_accounts=800, n_transfers=6000, seed=2)


def named(t, found):
    """Cases by account name and time, so two separate loads can be compared."""
    return sorted((c.rules, [(int(t.ts[r]), t.accounts[t.src[r]], t.accounts[t.dst[r]]) for r in c.rows])
                  for c in found)


def test_the_future_changes_nothing(files):
    """Days 1-5 must look the same whether or not the later days exist."""
    full, early = (data.load(*files, f"2022-09-{d}") for d in ("10", "05"))
    a, b = dict(replay.days(full, CFG)), dict(replay.days(early, CFG))
    assert len(b) == 5 and sum(map(len, b.values())) > 50
    for day in b:
        assert named(full, a[day]) == named(early, b[day])
        one = sorted(map(repr, signals.describe(full, day, a[day])))
        assert one == sorted(map(repr, signals.describe(early, day, b[day])))


def test_open_cases_never_see_the_future_while_growing(files):
    def opened(last_day):
        t = data.load(*files, last_day)
        desk = replay.Desk(t, CFG)
        for day, found in replay.days(t, CFG):
            if day <= first + 4:
                desk.evening(day, found, rank.score_day(t, day, found, CFG))
        return t, desk.opened

    first = int(np.datetime64("2022-09-01", "D").astype(int))
    (full, a), (early, b) = opened("2022-09-10"), opened("2022-09-05")
    assert len(a) > 20 and named(full, a) == named(early, b)


def test_a_case_never_holds_a_later_transfer(files):
    t = data.load(*files, "2022-09-10")
    for day, found in replay.days(t, CFG):
        assert all(t.ts[c.rows[-1]] // DAY == day for c in found)


def test_signals_ignore_the_answers(files):
    t = data.load(*files, "2022-09-10")
    day, found = list(replay.days(t, CFG))[4]
    before = signals.describe(t, day, found)
    lied = replace(t, laundering=~t.laundering, ring=np.zeros_like(t.ring))
    assert signals.describe(lied, day, found) == before
    assert named(lied, dict(replay.days(lied, CFG))[day]) == named(t, found)


def test_opening_respects_size_limit_repeats_and_daily_room():
    t = transfers([(i, i, i + 1, 10) for i in range(10)])

    def case(*rows):
        return build(t, [Hit("fan_in", np.array(rows))], 0.5)[0]

    big, first, second, repeat, new = case(0, 1, 2, 3), case(4, 5), case(6, 7), case(4, 5, 8), case(5, 8, 9)
    by_day, scores = {0: [second, big, first], 1: [repeat, new]}, {0: [1, 9, 5], 1: [9, 1]}
    desk = replay.Desk(t, LIMITS)
    for day in by_day:
        desk.evening(day, by_day[day], scores[day])
    assert [c.rows.tolist() for c in desk.opened] == [[4, 5], [5, 8, 9]]


def test_signals_and_flags_by_hand():
    # Account 9 pays 0, 1 and 2 once each. Account 0 also made one earlier payment.
    t = transfers([(0, 0, 5, 1), (10, 9, 0, 6000), (20, 9, 1, 6000), (DAY - 1, 9, 2, 9000), (DAY, 9, 3, 1)])
    s = signals.describe(t, 0, build(t, [Hit("fan_out", np.array([1, 2, 3]))], 0.5))[0]
    assert (s["partners"], s["once_each"], s["usd_median"]) == (3, 1.0, 6000)
    # Tomorrow's payment is not counted.
    assert (s["hub_activity"], s["hub_share"], s["partner_activity"]) == (3, 1.0, 1.0)
    f = CFG["flags"]
    assert rank.flag_points(s, f) == 3
    assert rank.flag_points(s | {"usd_median": 10, "once_each": 0.2}, f) == 1
    assert rank.flag_points(s | {"loop": 1.0, "fan_out": 0.0}, f) == f["loop_points"] + 1


def test_higher_places_go_to_larger_keys():
    rows = [{"loop": 0.0, "transfers": 9}, {"loop": 1.0, "transfers": 5}, {"loop": 0.0, "transfers": 2}]
    assert rank.smallest(rows, CFG).tolist() == [0, 2, 1]


def test_loops_are_raised_on_the_day_they_close():
    t = transfers([(0, 0, 1, 100), (DAY, 1, 2, 100), (3 * DAY, 2, 0, 100)])
    assert len(rules.cycles(t, CFG["cycle"])[0]) == 1
    assert {d: len(c) for d, c in replay.days(t, CFG)} == {0: 0, 1: 0, 2: 0, 3: 1}
