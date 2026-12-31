import numpy as np
from helpers import transfers

from undertow.cases import DAY
from undertow.grow import Ledger, extend

H = 60
OFF = {"follow_hours": 0, "both_ways": False, "next_door": 0, "next_door_hours": 96,
       "next_door_min_usd": 1000}
# Hub 0 pays 1, 2 and 3. Later it pays 4, and it also receives from 5.
FAN = [(0, 0, 1, 5000), (H, 0, 2, 5000), (2 * H, 0, 3, 5000), (3 * H, 5, 0, 5000), (DAY + H, 0, 4, 5000),
       (5 * DAY, 0, 6, 5000)]


def grown(rows, start, rules=("fan_out",), day=0, limit=100, **cfg):
    t = transfers(rows)
    return extend(Ledger(t), rules, np.array(start), day, OFF | cfg, limit).tolist()


def test_off_means_unchanged():
    assert grown(FAN, [0, 1, 2], day=9) == [0, 1, 2]


def test_follows_the_hub_day_by_day_and_then_stops():
    assert grown(FAN, [0, 1, 2], day=0, follow_hours=96) == [0, 1, 2]
    assert grown(FAN, [0, 1, 2], day=1, follow_hours=96) == [0, 1, 2, 4]
    assert grown(FAN, [0, 1, 2], day=9, follow_hours=96) == [0, 1, 2, 4]  # day 5 is past 96 hours


def test_follows_both_directions_when_asked():
    assert grown(FAN, [0, 1, 2], day=1, follow_hours=96, both_ways=True) == [0, 1, 2, 3, 4]


def test_too_big_to_read_means_no_growth():
    assert grown(FAN, [0, 1, 2], day=1, limit=3, follow_hours=96) == [0, 1, 2]


def test_loops_do_not_grow():
    assert grown(FAN, [0, 1, 2], rules=("cycle",), day=9, follow_hours=96, next_door=2) == [0, 1, 2]


def test_finds_the_account_collecting_from_the_partners():
    rows = FAN[:3] + [(5 * H, 1, 7, 4900), (6 * H, 2, 7, 4900), (7 * H, 3, 7, 4900), (8 * H, 3, 8, 4900),
                      (9 * H, 3, 7, 5)]  # account 8 collects once only, and the last payment is tiny
    assert grown(rows, [0, 1, 2], next_door=3) == [0, 1, 2, 3, 4, 5]
    assert grown(rows, [0, 1, 2], next_door=4) == [0, 1, 2]


def test_finds_the_account_that_supplied_the_senders():
    rows = [(0, 7, 1, 5000), (1, 7, 2, 5000), (2, 7, 3, 5000), (H, 1, 0, 4900), (2 * H, 2, 0, 4900),
            (3 * H, 3, 0, 4900)]
    assert grown(rows, [3, 4, 5], rules=("fan_in",), next_door=3) == [0, 1, 2, 3, 4, 5]
