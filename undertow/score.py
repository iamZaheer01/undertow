"""Compare opened cases with the known rings.

Only this, training and the export read the answers.
"""

from dataclasses import dataclass

import numpy as np

from .cases import DAY


@dataclass
class RingResult:
    kind: str
    size: int            # accounts in the ring
    best_case: float     # share of those accounts inside the single best case
    focus: float         # share of that case's transfers that belong to the ring
    anywhere: float      # share seen across all opened cases together


def ring_results(t, opened, days=None):
    """Ring completeness. A ring with fewer than two transfers left in the data is skipped.

    With days=(first, last), only rings whose latest transfer falls on those days are scored.
    """
    # An account only counts as seen if a case holds one of the ring's own transfers for it.
    # Otherwise a large case full of ordinary payments would score by brushing past the account.
    seen = {}
    for c, case in enumerate(opened):
        rows = case.rows[t.ring[case.rows] >= 0]
        for r in rows.tolist():
            seen.setdefault(int(t.ring[r]), {}).setdefault(c, set()).update((int(t.src[r]), int(t.dst[r])))
    results = []
    for ring, kind in enumerate(t.ring_kinds):
        rows = np.flatnonzero(t.ring == ring)
        if len(rows) < 2:
            continue
        if days and not days[0] <= t.ts[rows].max() // DAY <= days[1]:
            continue
        members = set(t.src[rows].tolist()) | set(t.dst[rows].tolist())
        parts = seen.get(ring, {})
        best, focus = 0.0, 0.0
        for c, found in parts.items():
            case_rows = opened[c].rows
            best, focus = max((best, focus), (len(found) / len(members),
                                              float(np.mean(t.ring[case_rows] == ring))))
        results.append(RingResult(
            kind, len(members),
            best_case=best, focus=focus, anywhere=len(set().union(*parts.values())) / len(members)))
    return results


def summary(t, opened):
    """The numbers that stop one giant case from looking like a win."""
    rows = np.unique(np.concatenate([c.rows for c in opened])) if opened else np.empty(0, np.int64)
    bad = int(t.laundering[rows].sum())
    return {
        "cases opened": len(opened),
        "cases with any laundering": sum(bool(t.laundering[c.rows].any()) for c in opened),
        "transfers to read": len(rows),
        "of those, laundering": bad,
        "laundering in the data": int(t.laundering.sum()),
        "largest case (transfers)": max((len(c.rows) for c in opened), default=0),
    }


def by_kind(results):
    out = {}
    for kind in sorted({r.kind for r in results}):
        group = [r for r in results if r.kind == kind]
        out[kind] = {
            "rings": len(group),
            "touched": sum(r.anywhere > 0 for r in group),
            "best case": float(np.mean([r.best_case for r in group])),
            "focus": float(np.mean([r.focus for r in group])),
            "anywhere": float(np.mean([r.anywhere for r in group])),
        }
    return out
