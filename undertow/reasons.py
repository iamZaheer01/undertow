"""Say in plain words why the model put a case on the desk."""

import numpy as np

from . import features
from .cases import DAY
from .grow import hub_of

GROUPS = {
    "pattern": ["loop", "fan_in", "fan_out", "transfers", "partners"],
    "amount": ["usd_median", "usd_total", "partner_usd"],
    "alike": ["usd_spread", "usd_range"],
    "once": ["once_each"],
    "timing": ["days", "active_days"],
    "hub": ["hub_out", "hub_in", "hub_share", "hub_flow"],
    "partners": ["partner_out", "partner_in", "partner_busy_share"],
    "bank": ["same_bank"],
}


def push(models, x):
    """How far each group of features moved each case's score, averaged over the models (TreeSHAP)."""
    each = np.mean([m.predict(x, pred_contrib=True) for m in models], 0)
    return {g: each[:, [features.NAMES.index(n) for n in names]].sum(1) for g, names in GROUPS.items()}


def money(x):
    return f"${x:,.0f}" if x >= 1 else f"${x:,.2f}"


def span(days):
    hours = days * 24
    return f"{round(hours)} hours" if hours >= 1.5 else "about an hour"


def facts(t, day, case, row):
    """What the sentences need: the model's own numbers, plus counts taken from the case's payments."""
    v = dict(zip(features.NAMES, row.tolist(), strict=True))
    src, dst = t.src[case.rows], t.dst[case.rows]
    pays = np.unique(np.stack([src, dst]), axis=1)
    payers, paid_by_each = np.unique(pays[0], return_counts=True)
    takers, payers_of_each = np.unique(pays[1], return_counts=True)
    hub = hub_of(t, case.rows)
    now = (t.ts[case.rows] >= (day + 1 - features.RECENT_DAYS) * DAY) & ((src == hub) | (dst == hub))
    return v | {
        "accounts": len(case.accounts),
        "payer": int(payers[paid_by_each.argmax()]), "paid": int(paid_by_each.max()),
        "taker": int(takers[payers_of_each.argmax()]), "payers": int(payers_of_each.max()),
        "one_loop": len(case.rows) == len(case.accounts) == len(payers) == len(takers),
        "hub_here": int(now.sum()), "hub_all": int(v["hub_out"] + v["hub_in"]),
    }


def sentence(group, v):
    """The fact behind a group, stated without saying whether it is good or bad."""
    n = int(v["transfers"])
    if group == "pattern":
        if v["loop"]:
            if v["fan_in"] or v["fan_out"]:
                return "Money returned to where it started, and one account dealt with many others."
            if v["one_loop"]:
                return f"The money went round in a loop: {n} payments over {span(v['days'])}."
            return f"Loops of money overlap here: {n} payments between {v['accounts']} accounts."
        if v["fan_in"] and v["fan_out"]:
            who = "It" if v["payer"] == v["taker"] else "Another account"
            return f"One account was paid by {v['payers']} others. {who} paid {v['paid']}."
        if v["fan_in"]:
            return f"One account was paid by {v['payers']} others within {span(v['days'])}."
        return f"One account paid {v['paid']} others within {span(v['days'])}."
    if group == "amount":
        return f"The typical payment is {money(np.exp(v['usd_median']))}."
    if group == "alike":
        ratio = np.exp(v["usd_spread"])
        if ratio < 1.05:
            return "The middle half of the payments are almost the same size."
        return f"Across the middle half of the payments, the largest is {ratio:,.1f} times the smallest."
    if group == "once":
        if v["accounts"] == n + 1:
            return f"There is one payment per partner: {n} payments, {v['accounts']} accounts."
        return f"There are {n} payments between {v['accounts']} accounts, so some appear more than once."
    if group == "timing":
        days = int(v["active_days"])
        if days > 1:
            return f"The payments fall on {days} different days."
        return "Every payment falls on one day."
    if group == "hub":
        return f"The central account had {v['hub_all']} payments in four days, and {v['hub_here']} are here."
    if group == "partners":
        busy = v["partner_busy_share"]
        return f"{busy:.0%} of the partners made or received 5 or more payments in four days."
    return f"{v['same_bank']:.0%} of the partners use the same bank as the central account."


def explain(models, t, day, found, most=3):
    """For each case: the facts that raised its score most, and the one that lowered it most."""
    x = features.table(t, day, found)
    pushes = push(models, x)
    out = []
    for i, case in enumerate(found):
        v = facts(t, day, case, x[i])
        ranked = sorted(((float(p[i]), g) for g, p in pushes.items()), reverse=True)
        up = [{"text": sentence(g, v), "push": round(p, 3)} for p, g in ranked[:most] if p > 0]
        down = [{"text": sentence(g, v), "push": round(p, 3)} for p, g in ranked[-1:] if p < 0]
        out.append({"for": up, "against": down})
    return out
