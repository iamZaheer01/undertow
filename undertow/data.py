"""Load the IBM transfers and the list of laundering rings.

Everything after this module works on plain NumPy arrays, sorted by time.
"""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import polars as pl

HEADER = ("Timestamp,From Bank,Account,To Bank,Account,Amount Received,Receiving Currency,"
          "Amount Paid,Payment Currency,Payment Format,Is Laundering")
COLS = ["ts", "from_bank", "from_acc", "to_bank", "to_acc", "amount_rec", "cur_rec",
        "amount_paid", "cur_paid", "format", "laundering"]
# Banks and accounts stay as text: read as numbers, bank "010" would become "10"
# and stop matching the ring file.
SCHEMA = {c: pl.String for c in COLS} | {
    "amount_rec": pl.Float64, "amount_paid": pl.Float64, "laundering": pl.Int8}
USD = "US Dollar"
CURRENCY = pl.Enum(["US Dollar", "Euro", "Yuan", "Yen", "Rupee", "Ruble", "UK Pound", "Swiss Franc", "Shekel",
                    "Saudi Riyal", "Mexican Peso", "Canadian Dollar", "Brazil Real", "Australian Dollar",
                    "Bitcoin"])


def last_day(name, cfg):
    """The last day of normal activity depends on the size of the dataset, e.g. LI-Medium."""
    size = name.split("-")[-1]
    if size not in cfg["data"]["last_day"]:
        raise ValueError(f"Add the last normal day for {size} datasets to config.toml")
    return cfg["data"]["last_day"][size]


@dataclass
class Transfers:
    ts: np.ndarray          # minutes since 1970, ascending
    src: np.ndarray         # account number, an index into `accounts`
    dst: np.ndarray
    usd: np.ndarray         # amount paid, converted to US dollars
    laundering: np.ndarray  # the label. Rules must never read this.
    ring: np.ndarray        # index into `ring_kinds`, or -1. Never read by rules either.
    accounts: np.ndarray    # "bank_account" text ids
    ring_kinds: list[str]
    bank: np.ndarray = None     # bank number of each account
    ach: np.ndarray = None      # paid by ACH? A giveaway, kept only to measure how much it gives away
    notes: dict = field(default_factory=dict)

    def __len__(self):
        return len(self.ts)


def read_rings(path):
    """Parse the ring file into one table of transfers plus the kind of each ring."""
    kinds, lines, ids = [], [], []
    inside = False
    for raw in Path(path).read_text().splitlines():
        line = raw.strip()
        if line.startswith("BEGIN LAUNDERING ATTEMPT"):
            kinds.append(line.split(" - ", 1)[1].split(":")[0].strip().lower())
            inside = True
        elif line.startswith("END LAUNDERING ATTEMPT"):
            inside = False
        elif line and inside:
            lines.append(line)
            ids.append(len(kinds) - 1)
        elif line:
            raise ValueError(f"Unexpected line outside a ring: {line[:80]}")
    if not lines:
        raise ValueError(f"No rings found in {path}")
    table = pl.read_csv("\n".join(lines).encode(), has_header=False, new_columns=COLS,
                        schema_overrides=SCHEMA)
    return table.with_columns(pl.Series("ring", ids, dtype=pl.Int32)), kinds


def usd_rates(df):
    """US dollars per unit of each currency, taken from the exchanges in the file itself."""
    pairs = df.filter(pl.col("cur_rec") != pl.col("cur_paid"))
    bought = pairs.filter(pl.col("cur_rec") == USD).select(
        cur="cur_paid", usd="amount_rec", amount="amount_paid")
    sold = pairs.filter(pl.col("cur_paid") == USD).select(
        cur="cur_rec", usd="amount_paid", amount="amount_rec")
    # Total over total, because single amounts are rounded. That matters for Bitcoin, where an
    # exchange can be as small as 0.000001.
    both = pl.concat([bought, sold])
    total = both.group_by("cur").agg(rate=pl.col("usd").sum() / pl.col("amount").sum())
    rates = dict(total.iter_rows())
    rates[USD] = 1.0
    return rates


def _blocks(path, size):
    """The file's rows in pieces, so a 3 GB file never has to fit in memory as text."""
    with open(path, "rb") as f:
        header = f.readline().decode("utf-8").strip()
        if header != HEADER:
            raise ValueError(f"Unexpected columns in {path}: {header}")
        while piece := f.read(size):
            piece += f.readline()  # finish the last line
            yield pl.read_csv(piece, has_header=False, new_columns=COLS, schema_overrides=SCHEMA)


def _match_rings(laundering, ring_rows):
    """Find each listed ring transfer among the laundering rows. Identical rows pair off one to one."""
    key = COLS[:-1]
    copy = pl.int_range(pl.len()).over(key).alias("copy")
    return laundering.with_columns(copy).join(
        ring_rows.select(*key, "ring", copy), on=[*key, "copy"], how="inner").select("row", "ring")


def load(trans_path, rings_path, last_day, block_bytes=250_000_000):
    ends = (int(np.datetime64(last_day, "D").astype(int)) + 1) * 1440
    parts, names, exchanges, laundering, total, seen = [], [], [], [], 0, 0
    for df in _blocks(trans_path, block_bytes):
        df = df.with_columns(
            row=pl.int_range(total, total + len(df)),
            minute=pl.col("ts").str.to_datetime("%Y/%m/%d %H:%M").dt.epoch("s") // 60,
            src=pl.col("from_bank") + "_" + pl.col("from_acc"),
            dst=pl.col("to_bank") + "_" + pl.col("to_acc"))
        total += len(df)
        exchanges.append(df.filter(pl.col("cur_rec") != pl.col("cur_paid")).select(
            "minute", "amount_rec", "cur_rec", "amount_paid", "cur_paid"))
        laundering.append(df.filter(pl.col("laundering") == 1).select(*COLS, "row"))
        # Accounts are numbered within this block for now, and renumbered once all are known.
        local = pl.concat([df["src"], df["dst"]]).unique(maintain_order=True)
        index = pl.DataFrame({"name": local, "i": np.arange(seen, seen + len(local), dtype=np.int32)})
        names.append(local)
        seen += len(local)
        a, b = (df.select(name=side).join(index, on="name", how="left", maintain_order="left")["i"]
                for side in ("src", "dst"))
        parts.append(df.select("minute", "amount_paid", pl.col("cur_paid").cast(CURRENCY),
                               pl.col("laundering") == 1, ach=pl.col("format") == "ACH", a=a, b=b))
        del df
    df = pl.concat(parts)
    del parts

    everyone = pl.concat(names)
    accounts = everyone.unique().sort()
    number = everyone.to_frame("name").join(
        pl.DataFrame({"name": accounts, "i": np.arange(len(accounts), dtype=np.int32)}),
        on="name", how="left", maintain_order="left")["i"].to_numpy()
    src, dst = number[df["a"].to_numpy()], number[df["b"].to_numpy()]
    minute, bad = df["minute"].to_numpy(), df["laundering"].to_numpy()
    ring_rows, kinds = read_rings(rings_path)
    found = _match_rings(pl.concat(laundering), ring_rows)
    ring = np.full(total, -1, np.int32)
    ring[found["row"].to_numpy()] = found["ring"].to_numpy()

    # Rates come from the first day only, so later days cannot influence earlier ones. Same-account
    # rows are still included here: that is where nearly all the currency exchanges are.
    exchanges = pl.concat(exchanges)
    rates = usd_rates(exchanges.filter(pl.col("minute") // 1440 == minute.min() // 1440))
    missing = set(df["cur_paid"].cast(pl.String).unique()) - set(rates)
    if missing:
        raise ValueError(f"No first-day exchange rate for: {sorted(missing)}")
    rate = np.array([rates.get(c, np.nan) for c in CURRENCY.categories])
    usd = df["amount_paid"].to_numpy() * rate[df["cur_paid"].to_physical().to_numpy()]
    ach = df["ach"].to_numpy()
    del df

    late, own = minute >= ends, src == dst
    notes = {"rows in file": total, "ring transfers": len(ring_rows),
             "ring transfers not found": len(ring_rows) - len(found)}
    for name, rows in (("dropped: after last day", late), ("dropped: to the same account", own & ~late)):
        notes[name] = int(rows.sum())
        notes[name + ", laundering"] = int(bad[rows].sum())
        notes[name + ", in a ring"] = int((ring[rows] >= 0).sum())
    keep = np.flatnonzero(~late & ~own)
    keep = keep[np.argsort(minute[keep], kind="stable")]
    # Drop accounts that only appeared in removed rows, and close the gaps in the numbering.
    used = np.zeros(len(accounts), bool)
    used[src[keep]] = used[dst[keep]] = True
    renumber = np.cumsum(used, dtype=np.int32) - 1
    accounts = accounts.filter(pl.Series(used))
    return Transfers(
        ts=minute[keep], src=renumber[src[keep]], dst=renumber[dst[keep]], usd=usd[keep],
        laundering=bad[keep], ring=ring[keep], accounts=accounts.to_numpy(), ring_kinds=kinds, notes=notes,
        bank=accounts.str.split("_").list.first().rank("dense").to_numpy().astype(np.int32), ach=ach[keep])
