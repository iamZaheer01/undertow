import numpy as np

from undertow.data import Transfers


def transfers(rows, n_accounts=None, rings=None, kinds=()):
    """rows: (minute, from, to, usd). rings: ring index per row, or -1. Must be in time order."""
    ts, src, dst, usd = (np.array(c) for c in zip(*rows, strict=True))
    assert (np.diff(ts) >= 0).all()
    n = n_accounts or int(max(src.max(), dst.max())) + 1
    ring = np.array(rings if rings is not None else [-1] * len(rows))
    return Transfers(ts=ts.astype(np.int64), src=src.astype(np.int32), dst=dst.astype(np.int32),
                     usd=usd.astype(float), laundering=ring >= 0, ring=ring,
                     accounts=np.array([str(i) for i in range(n)]), ring_kinds=list(kinds))


def random_world(rng, n_accounts, n_rows, minutes):
    ts = np.sort(rng.integers(0, minutes, n_rows))
    src = rng.integers(0, n_accounts, n_rows)
    dst = (src + rng.integers(1, n_accounts, n_rows)) % n_accounts
    usd = rng.choice([100, 110, 125, 140, 300], n_rows)
    return transfers(list(zip(ts, src, dst, usd, strict=True)), n_accounts)
