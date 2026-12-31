"""What a case looks like, in numbers a ranking can use.

Uses only transfers up to the evening of the case. Never uses the label or the payment
format: ACH alone gives away most of the laundering in this data.
"""

import numpy as np

from .cases import DAY


def _quantile_spread(x):
    lo, hi = np.percentile(np.log(np.maximum(x, 0.01)), [25, 75])
    return hi - lo


def describe(t, day, found):
    """One dict of signals per case."""
    end = np.searchsorted(t.ts, (day + 1) * DAY)
    n = len(t.accounts)
    activity = np.bincount(t.src[:end], minlength=n) + np.bincount(t.dst[:end], minlength=n)
    out = []
    for c in found:
        src, dst, usd = t.src[c.rows], t.dst[c.rows], t.usd[c.rows]
        ids, times = np.unique(np.concatenate([src, dst]), return_counts=True)
        hub = ids[times.argmax()]
        others = ids[ids != hub]
        out.append({
            "loop": float("cycle" in c.rules),
            "fan_in": float("fan_in" in c.rules),
            "fan_out": float("fan_out" in c.rules),
            "transfers": len(c.rows),
            "partners": len(others),
            "once_each": len(others) / len(c.rows),            # 1 when nobody pays twice
            "usd_median": float(np.median(usd)),
            "usd_total": float(usd.sum()),
            "usd_spread": float(_quantile_spread(usd)),        # small when amounts look alike
            "hub_activity": int(activity[hub]),
            "hub_share": len(c.rows) / int(activity[hub]),     # how much of the hub's life this is
            "partner_activity": float(np.median(activity[others])),
            "days": float((t.ts[c.rows[-1]] - t.ts[c.rows[0]]) / DAY),
        })
    return out
