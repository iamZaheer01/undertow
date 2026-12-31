"""python -m undertow          run on the IBM data in data/raw
python -m undertow --toy    run on the made-up test world
"""

import argparse
import time
import tomllib
from collections import Counter
from pathlib import Path

from . import data, rank, replay, score, toy


def main():
    ap = argparse.ArgumentParser(prog="undertow")
    ap.add_argument("--toy", action="store_true")
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--set", default="HI-Small", help="which IBM dataset, e.g. HI-Small")
    ap.add_argument("--config", default="config.toml")
    a = ap.parse_args()
    cfg = tomllib.loads(Path(a.config).read_text())

    raw = Path(a.raw)
    files = raw / f"{a.set}_Trans.csv", raw / f"{a.set}_Patterns.txt"
    if a.toy:
        files = toy.write("data/toy")
        print("MADE-UP DATA: this checks the code, it is not a result.\n")
    missing = [str(f) for f in files if not f.exists()]
    if missing:
        ap.exit(1, f"Missing {', '.join(missing)}. The README says where to get them.\n")

    clock = time.perf_counter()

    def took(step):
        nonlocal clock
        now = time.perf_counter()
        print(f"[{step}: {now - clock:.1f} s]")
        clock = now

    t = data.load(*files, data.last_day("Small" if a.toy else a.set, cfg))
    took("load")
    for k, v in t.notes.items():
        print(f"  {k}: {v:,}")
    print(f"  transfers kept: {len(t):,} between {len(t.accounts):,} accounts")

    desk, everything = replay.Desk(t, cfg), []
    for day, found in replay.days(t, cfg):
        desk.evening(day, found, rank.score_day(t, day, found, cfg))
        everything += found
    opened = desk.opened
    print(f"  loop searches cut short: {t.notes['loop searches cut short']:,} of {len(t):,}")
    if not a.toy:
        rank.warn_if_seen(a.set, cfg)
    took("find, rank and open cases")
    print("  rules behind the opened cases:", dict(Counter(r for c in opened for r in c.rules)))
    for label, chosen in (("every case", everything),
                          (f"{cfg['cases']['per_day']} a day", opened)):
        print(f"\n== {label} ==")
        for k, v in score.summary(t, chosen).items():
            print(f"  {k}: {v:,}")
        print(f"  {'ring kind':<16}{'rings':>6}{'touched':>9}{'best case':>11}{'focus':>8}{'anywhere':>10}")
        for kind, r in score.by_kind(score.ring_results(t, chosen)).items():
            print(f"  {kind:<16}{r['rings']:>6}{r['touched']:>9}{r['best case']:>11.0%}"
                  f"{r['focus']:>8.0%}{r['anywhere']:>10.0%}")


if __name__ == "__main__":
    main()
