"""Say in plain words why the model put a case on the desk."""

import numpy as np

from . import features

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


def sentence(group, row):
    """The fact behind a group, stated without saying whether it is good or bad."""
    v = dict(zip(features.NAMES, row, strict=True))
    n, partners = int(v["transfers"]), int(v["partners"])
    if group == "pattern":
        if v["loop"]:
            if v["fan_in"] or v["fan_out"]:
                return "Money returned to where it started, and one account dealt with many others."
            return f"The money went round in a loop: {n} payments over {span(v['days'])}."
        if v["fan_in"] and v["fan_out"]:
            return f"One account both collected from and paid out to a group of {partners} accounts."
        if v["fan_in"]:
            return f"One account was paid by {partners} others within {span(v['days'])}."
        return f"One account paid {partners} others within {span(v['days'])}."
    if group == "amount":
        return f"The typical payment is {money(np.exp(v['usd_median']))}."
    if group == "alike":
        ratio = np.exp(v["usd_spread"])
        if ratio < 1.05:
            return "The middle half of the payments are almost the same size."
        return f"Across the middle half of the payments, the largest is {ratio:,.1f} times the smallest."
    if group == "once":
        if v["once_each"] >= 0.999:
            return "Nobody appears twice: there is one payment per partner."
        return f"There are {n} payments between {partners + 1} accounts, so some partners repeat."
    if group == "timing":
        days = int(v["active_days"])
        if days > 1:
            return f"The payments fall on {days} different days."
        return "Every payment falls on one day."
    if group == "hub":
        share = min(v["hub_share"], 1)
        return f"These payments are {share:.0%} of what the central account did in four days."
    if group == "partners":
        busy = v["partner_busy_share"]
        return f"{busy:.0%} of the partners made or received 5 or more payments in four days."
    return f"{v['same_bank']:.0%} of the partners use the same bank as the central account."


def explain(models, x, most=3):
    """For each case: the facts that raised its score most, and the one that lowered it most."""
    pushes = push(models, x)
    out = []
    for i, row in enumerate(x):
        ranked = sorted(((float(p[i]), g) for g, p in pushes.items()), reverse=True)
        up = [{"text": sentence(g, row), "push": round(p, 3)} for p, g in ranked[:most] if p > 0]
        down = [{"text": sentence(g, row), "push": round(p, 3)} for p, g in ranked[-1:] if p < 0]
        out.append({"for": up, "against": down})
    return out
