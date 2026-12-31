"""Ways to order the day's cases: three simple rules to compare with, the red flags, and the model."""

import json
from functools import cache
from pathlib import Path

import lightgbm as lgb
import numpy as np

from . import features, signals


def biggest(signals, cfg):
    """The first version: rule weight, then total dollars."""
    w = cfg["cases"]["weights"]
    return _places([(w["cycle"] * s["loop"] + w["fan_in"] * s["fan_in"] + w["fan_out"] * s["fan_out"],
                     s["usd_total"]) for s in signals])


def smallest(signals, cfg):
    """Loops first, then whatever is quickest to read. A check that size alone is not the answer."""
    return _places([(s["loop"], -s["transfers"]) for s in signals])


def flag_points(s, f):
    points = f["loop_points"] * s["loop"] + (s["usd_median"] >= f["min_usd_median"])
    if s["fan_out"]:
        points += (s["once_each"] >= f["fan_out_once_each"]) + (s["usd_spread"] <= f["fan_out_max_spread"])
    if s["fan_in"]:
        points += ((s["partner_activity"] >= f["fan_in_partner_activity"])
                   + (s["days"] >= f["fan_in_min_days"]))
    return float(points)


def flags(signals, cfg):
    """Most red flags first. Ties go to the shorter case."""
    return _places([(flag_points(s, cfg["flags"]), -s["transfers"]) for s in signals])


def flags_usd(signals, cfg):
    """Most red flags first. Ties go to the larger typical payment."""
    return _places([(flag_points(s, cfg["flags"]), s["usd_median"]) for s in signals])


def _places(keys):
    """Turn sort keys into scores: the largest key gets the highest score."""
    order = sorted(range(len(keys)), key=lambda i: keys[i])
    out = np.empty(len(keys))
    out[order] = np.arange(len(keys))
    return out


RANKINGS = {"biggest": biggest, "smallest": smallest, "flags": flags, "flags_usd": flags_usd}


@cache
def models(folder):
    files = sorted(Path(folder).glob("seed*.txt"))
    if not files:
        raise FileNotFoundError(
            f"No trained model in {folder}. Run: python -m undertow.learn HI-Small LI-Small")
    return [lgb.Booster(model_file=str(f)) for f in files]


def seen_in_training(name, cfg):
    """Scores on data the model learned from look better than they are."""
    file = Path(cfg["cases"].get("model", "")) / "trained_on.json"
    return cfg["cases"]["ranking"] == "model" and file.exists() and name in json.loads(file.read_text())


def warn_if_seen(name, cfg):
    if seen_in_training(name, cfg):
        print(f"NOTE: the model was trained on {name}, so these scores are flattering, not a test.")


def score_day(t, day, found, cfg):
    """One score per case, using the ranking named in the config."""
    name = cfg["cases"]["ranking"]
    if name != "model":
        return RANKINGS[name](signals.describe(t, day, found), cfg)
    if not found:
        return np.empty(0)
    x = features.table(t, day, found)
    return np.mean([m.predict(x) for m in models(cfg["cases"]["model"])], 0)
