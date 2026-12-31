"""Train the learned ranking.

python -m undertow.learn HI-Small LI-Small

The model learns, for each case, how much of a laundering ring it would show an investigator.
"""

import argparse
import json
import tomllib
from pathlib import Path

import lightgbm as lgb
import numpy as np

from . import data, features, replay

SETTINGS = {
    "objective": "cross_entropy", "learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 30,
    "feature_fraction": 0.6, "bagging_fraction": 0.7, "bagging_freq": 1, "lambda_l2": 5,
    "deterministic": True, "force_col_wise": True, "num_threads": 8, "verbosity": -1,
}
ROUNDS, SEEDS = 200, 3


def targets(t, found):
    """Share of a ring's accounts each case shows, for the ring it shows best. 0 if it shows none."""
    members = {}
    for r in np.flatnonzero(t.ring >= 0).tolist():
        members.setdefault(int(t.ring[r]), set()).update((int(t.src[r]), int(t.dst[r])))
    y = np.zeros(len(found))
    for i, c in enumerate(found):
        rows = c.rows[t.ring[c.rows] >= 0]
        for ring in set(t.ring[rows].tolist()):
            mine = rows[t.ring[rows] == ring]
            if len(mine) >= 2:  # one transfer on its own does not show a ring
                shown = set(t.src[mine].tolist()) | set(t.dst[mine].tolist())
                y[i] = max(y[i], len(shown) / len(members[ring]))
    return y


def examples(t, cfg):
    x, y = [], []
    for day, found in replay.days(t, cfg):
        found = [c for c in found if len(c.rows) <= cfg["cases"]["max_transfers"]]
        x.append(features.table(t, day, found))
        y.append(targets(t, found))
    return np.vstack(x), np.concatenate(y)


def train(x, y):
    return [lgb.train(SETTINGS | {"seed": s}, lgb.Dataset(x, y, feature_name=features.NAMES), ROUNDS)
            for s in range(SEEDS)]


def main():
    ap = argparse.ArgumentParser(prog="undertow.learn")
    ap.add_argument("sets", nargs="+")
    ap.add_argument("--config", default="config.toml")
    a = ap.parse_args()
    cfg = tomllib.loads(Path(a.config).read_text(encoding="utf-8"))
    parts = []
    for name in a.sets:
        t = data.load(f"data/raw/{name}_Trans.csv", f"data/raw/{name}_Patterns.txt", data.last_day(name, cfg))
        parts.append(examples(t, cfg))
        print(f"{name}: {len(parts[-1][1]):,} cases, {int((parts[-1][1] > 0).sum()):,} show part of a ring")
    models = train(np.vstack([p[0] for p in parts]), np.concatenate([p[1] for p in parts]))
    folder = Path(cfg["cases"]["model"])
    folder.mkdir(parents=True, exist_ok=True)
    for i, m in enumerate(models):
        m.save_model(folder / f"seed{i}.txt")
    (folder / "trained_on.json").write_text(json.dumps(a.sets))
    gain = np.mean([m.feature_importance("gain") for m in models], 0)
    print("What it looks at:", ", ".join(f"{features.NAMES[i]} {gain[i] / gain.sum():.0%}"
                                          for i in np.argsort(-gain)[:10]))


if __name__ == "__main__":
    main()
