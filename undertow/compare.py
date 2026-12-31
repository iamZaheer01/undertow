"""Compare versions of the settings on one stretch of days.

python -m undertow.compare 7-8 configs/step3.toml configs/step4.toml
python -m undertow.compare 1-10 configs/step3.toml configs/step4.toml --set LI-Small

Final tests, each run once: HI-Small days 9-10 (step 3), LI-Small (step 4), LI-Medium (step 5).
"""

import argparse
import tomllib
from pathlib import Path

import numpy as np

from . import data, grow, rank, replay, score

SEPT_1 = int(np.datetime64("2022-09-01", "D").astype(int))


def main():
    ap = argparse.ArgumentParser(prog="undertow.compare")
    ap.add_argument("days", help="first-last, for example 7-8")
    ap.add_argument("configs", nargs="+")
    ap.add_argument("--set", default="HI-Small")
    ap.add_argument("--fresh", action="store_true", help="open no cases before the first day")
    ap.add_argument("--per-day", type=int, nargs="+", default=[50], help="cases opened each day")
    a = ap.parse_args()
    start, end = map(int, a.days.split("-"))
    days = SEPT_1 + start - 1, SEPT_1 + end - 1
    # Later days are cut off while loading, so they cannot leak into the numbers.
    t = data.load(f"data/raw/{a.set}_Trans.csv", f"data/raw/{a.set}_Patterns.txt", f"2022-09-{end:02d}")
    print(f"{a.set}, days {start}-{end}: {len(t):,} transfers, {int(t.laundering.sum()):,} laundering",
          flush=True)

    desks, ledger = {}, grow.Ledger(t)
    for path in a.configs:
        cfg = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        # Versions that find the same cases share that slow part.
        key = repr([cfg[k] for k in ("fan_in", "fan_out", "cycle")] + [cfg["cases"]["merge_overlap"]])
        desks.setdefault(key, {})[path] = [
            replay.Desk(t, cfg | {"cases": cfg["cases"] | {"per_day": n}}, ledger) for n in a.per_day]
    for group in desks.values():
        for day, found in replay.days(t, next(iter(group.values()))[0].cfg):
            if a.fresh and day < days[0]:
                continue
            for team in group.values():
                scores = rank.score_day(t, day, found, team[0].cfg)
                for desk in team:
                    desk.evening(day, found, scores)
    print(f"loop searches cut short: {t.notes['loop searches cut short']:,} of {len(t):,}")
    for path in a.configs:
        rank.warn_if_seen(a.set, tomllib.loads(Path(path).read_text(encoding="utf-8")))
    desks = {path: team for group in desks.values() for path, team in group.items()}
    for i, n in enumerate(a.per_day):
        print(f"\n=== {n} cases a day ===")
        base = None
        for path in a.configs:
            opened = desks[path][i].opened
            # Only rings still active in the chosen days are scored.
            base = report(path, t, score.ring_results(t, opened, days),
                          [c for c in opened if days[0] <= c.day <= days[1]], base)


def report(name, t, results, opened, base):
    best = np.array([r.best_case for r in results])
    base = best if base is None else base
    # Resample whole rings to see how much the average depends on which rings we happened to get.
    picks = np.random.default_rng(0).integers(0, len(best), (10000, len(best)))
    low, high = np.percentile(best[picks].mean(1), [2.5, 97.5])
    dlow, dhigh = np.percentile((best - base)[picks].mean(1), [2.5, 97.5])
    touched = [r for r in results if r.anywhere > 0]
    s = score.summary(t, opened)
    print(f"\n{name}: best case {best.mean():.1%} (95% range {low:.1%} to {high:.1%}), "
          f"gain over the first {np.mean(best - base):+.1%} ({dlow:+.1%} to {dhigh:+.1%})")
    print(f"  {len(results)} rings, {len(touched)} touched, "
          f"focus {np.mean([r.focus for r in touched]) if touched else 0:.0%} when touched; "
          f"{s['cases with any laundering']} of {s['cases opened']} cases hold laundering; "
          f"{s['of those, laundering']:,} of {s['transfers to read']:,} transfers read are laundering")
    print("  " + ", ".join(f"{k} {v['best case']:.0%}" for k, v in score.by_kind(results).items()))
    return base


if __name__ == "__main__":
    main()
