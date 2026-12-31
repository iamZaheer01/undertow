"""Numbers describing each case, for the learned ranking. All cases of a day at once.

Same promises as signals.py: only transfers seen by that evening, never the label, never the
payment format. Activity is counted over a fixed number of recent days, not since the start of
the file, so the numbers mean the same thing on day 5 and on day 15.
"""

import numpy as np

from .cases import DAY

NAMES = [
    "loop", "fan_in", "fan_out", "transfers", "partners", "once_each", "usd_median", "usd_total",
    "usd_spread", "usd_range", "days", "active_days", "hub_out", "hub_in", "hub_share", "hub_flow",
    "partner_out", "partner_in", "partner_busy_share", "partner_usd", "same_bank",
]


RECENT_DAYS = 4


def table(t, day, found, recent_days=RECENT_DAYS, giveaway=False):
    """One row per case, one column per name in NAMES (plus the ACH share if `giveaway`)."""
    k = len(found)
    if k == 0:
        return np.empty((0, len(NAMES) + giveaway))
    size = np.array([len(c.rows) for c in found])
    rows, case = np.concatenate([c.rows for c in found]), np.repeat(np.arange(k), size)
    src, dst, usd, ts = t.src[rows], t.dst[rows], t.usd[rows], t.ts[rows]
    n = len(t.accounts)

    a, b = np.searchsorted(t.ts, [(day + 1 - recent_days) * DAY, (day + 1) * DAY])
    out_n, in_n = np.bincount(t.src[a:b], minlength=n), np.bincount(t.dst[a:b], minlength=n)
    out_usd = np.bincount(t.src[a:b], t.usd[a:b], n)
    in_usd = np.bincount(t.dst[a:b], t.usd[a:b], n)

    # The hub is the account in most of the case's transfers. Everyone else is a partner.
    both = np.concatenate([case * n + src, case * n + dst])
    member, times = np.unique(both, return_counts=True)
    owner, account = member // n, member % n
    order = np.lexsort((account, -times, owner))
    leads = order[np.r_[True, owner[order][1:] != owner[order][:-1]]]
    hub = account[leads]
    partner = np.ones(len(member), bool)
    partner[leads] = False
    owner, account = owner[partner], account[partner]
    partners = np.bincount(owner, minlength=k)

    low, mid, high = _quantiles(case, np.log(np.maximum(usd, 0.01)), size, (0.25, 0.5, 0.75))
    least, most = _quantiles(case, np.log(np.maximum(usd, 0.01)), size, (0.0, 1.0))
    first, last = _quantiles(case, ts.astype(float), size, (0.0, 1.0))
    busy = out_n[account] + in_n[account]
    columns = [
        np.array([float(name in c.rules) for c in found]) for name in ("cycle", "fan_in", "fan_out")]
    columns += [
        size, partners, partners / size, mid, np.log(np.bincount(case, usd, k) + 0.01), high - low,
        most - least, (last - first) / DAY,
        np.bincount(np.unique(case * 100000 + ts // DAY) // 100000, minlength=k),
        out_n[hub], in_n[hub], size / np.maximum(out_n[hub] + in_n[hub], 1),
        np.log((out_usd[hub] + 1) / (in_usd[hub] + 1)),
        _quantiles(owner, out_n[account].astype(float), partners, (0.5,))[0],
        _quantiles(owner, in_n[account].astype(float), partners, (0.5,))[0],
        np.bincount(owner, busy >= 5, k) / partners,
        _quantiles(owner, np.log(out_usd[account] + in_usd[account] + 1), partners, (0.5,))[0],
        np.bincount(owner, t.bank[account] == t.bank[hub[owner]], k) / partners,
    ]
    if giveaway:
        columns.append(np.bincount(case, t.ach[rows], k) / size)
    return np.column_stack(columns).astype(float)


def _quantiles(group, values, size, qs):
    """Quantiles of each group, with the usual linear interpolation. `group` runs 0, 1, 2, ..."""
    ordered = values[np.lexsort((values, group))]
    start = np.concatenate([[0], np.cumsum(size)[:-1]])
    out = []
    for q in qs:
        at = q * (size - 1)
        lower = np.floor(at).astype(int)
        upper = np.minimum(lower + 1, size - 1)
        a, b = ordered[start + lower], ordered[start + upper]
        out.append(a + (b - a) * (at - lower))
    return out
