"""Turn hits into cases."""

from dataclasses import dataclass

import numpy as np

DAY = 24 * 60


@dataclass
class Case:
    rows: np.ndarray
    accounts: np.ndarray
    rules: tuple[str, ...]
    day: int        # day of the last transfer: the case cannot be opened before then
    usd: float


def build(t, hits, merge_overlap):
    """Merge two hits when they share at least `merge_overlap` of the smaller one's transfers.

    Sharing a single transfer is not enough. A payment from A to B belongs to both A's fan-out
    and B's fan-in, so in a busy network that would chain everything into one giant case.
    """
    parent = list(range(len(hits)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    if hits:
        # List every (transfer, hit) pair in order, then compare neighbours at growing distance.
        # Two hits next to each other on the same transfer share it.
        lengths = np.array([len(h.rows) for h in hits])
        rows, owner = np.concatenate([h.rows for h in hits]), np.repeat(np.arange(len(hits)), lengths)
        order = np.lexsort((owner, rows))
        rows, owner = rows[order], owner[order]
        pairs, gap = [], 1
        while len(same := np.flatnonzero(rows[gap:] == rows[:-gap])):
            pairs.append(owner[same] * len(hits) + owner[same + gap])
            gap += 1
        if pairs:
            pair, shared = np.unique(np.concatenate(pairs), return_counts=True)
            i, j = pair // len(hits), pair % len(hits)
            enough = shared >= merge_overlap * np.minimum(lengths[i], lengths[j])
            for a, b in zip(i[enough].tolist(), j[enough].tolist(), strict=True):
                parent[root(a)] = root(b)
    groups = {}
    for i in range(len(hits)):
        groups.setdefault(root(i), []).append(hits[i])

    cases = []
    for group in groups.values():
        rows = np.unique(np.concatenate([h.rows for h in group]))
        rules = tuple(sorted({h.rule for h in group}))
        cases.append(Case(
            rows=rows, accounts=np.unique(np.concatenate([t.src[rows], t.dst[rows]])), rules=rules,
            day=int(t.ts[rows].max() // DAY), usd=float(t.usd[rows].sum())))
    return cases
