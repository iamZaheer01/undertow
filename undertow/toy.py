"""A small made-up bank world, written in the IBM file format.

It exists to test the code. Scores on it say nothing about real performance.
"""

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from .data import HEADER

START = datetime(2022, 9, 1)
PER_USD = {"US Dollar": 1.0, "Euro": 0.85, "Yuan": 6.7}


def write(folder, n_accounts=2000, n_transfers=20000, rings_each=5, seed=0):
    rng = np.random.default_rng(seed)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    currencies = list(PER_USD)

    def name(i):
        return f"{i % 40:03d}", f"8{i:08X}"

    def line(minute, a, b, usd, laundering, paid=None, received=None):
        paid = paid or currencies[rng.integers(3)]
        received = received or paid
        when = (START + timedelta(minutes=int(minute))).strftime("%Y/%m/%d %H:%M")
        return ",".join([when, *name(a), *name(b), f"{usd * PER_USD[received]:.2f}", received,
                         f"{usd * PER_USD[paid]:.2f}", paid, "ACH", str(laundering)])

    minutes = rng.integers(0, 10 * 1440, n_transfers)
    src, dst = rng.integers(0, n_accounts, (2, n_transfers))  # a few land on the same account
    usd = np.round(rng.lognormal(7, 1.5, n_transfers) + 5, 2)
    rows = [line(m, a, b, u, 0) for m, a, b, u in zip(minutes, src, dst, usd, strict=True)]
    # As in the real file, money changes currency inside one account, not on its way to another.
    rows += [line(k, k, k, 1000 + k, 0, paid=currencies[k % 3], received=currencies[k // 3 % 3])
             for k in range(90)]

    rings = []
    for _ in range(rings_each):
        for kind in ("FAN-IN", "FAN-OUT", "CYCLE"):
            k = int(rng.integers(8, 15)) if kind != "CYCLE" else int(rng.integers(3, 8))
            members = rng.choice(n_accounts, k + 1, replace=False)
            times = np.sort(rng.choice(3 * 1440, k, replace=False)) + rng.integers(0, 7 * 1440)
            amounts = rng.uniform(9000, 10000, k)
            if kind == "FAN-IN":
                legs = [(m, members[0]) for m in members[1:]]
            elif kind == "FAN-OUT":
                legs = [(members[0], m) for m in members[1:]]
            else:
                legs = [(members[i], members[(i + 1) % k]) for i in range(k)]
            ring = [line(t, a, b, u, 1) for t, (a, b), u in zip(times, legs, amounts, strict=True)]
            rows += ring
            rings += [f"BEGIN LAUNDERING ATTEMPT - {kind}:  Made up", *ring,
                      f"END LAUNDERING ATTEMPT - {kind}", ""]
    # The real file has a tail of mostly laundering after the last day. Copy that trap too.
    rows += [line(12 * 1440 + i, i, i + 1, 500, 1) for i in range(20)]
    rng.shuffle(rows)
    trans, patterns = folder / "Toy_Trans.csv", folder / "Toy_Patterns.txt"
    trans.write_text("\n".join([HEADER, *rows]) + "\n")
    patterns.write_text("\n".join(rings) + "\n")
    return trans, patterns
