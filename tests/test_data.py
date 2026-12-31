import numpy as np
import pytest

from undertow import data, toy


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    files = toy.write(tmp_path_factory.mktemp("toy"), n_accounts=300, n_transfers=3000, rings_each=3, seed=1)
    return files, data.load(*files, "2022-09-10")


def test_traps_are_removed(world):
    _, t = world
    assert t.notes["dropped: after last day"] == t.notes["dropped: after last day, laundering"] == 20
    assert t.notes["dropped: to the same account"] > 0
    assert (t.src != t.dst).all() and (np.diff(t.ts) >= 0).all()
    assert t.ts.max() < np.datetime64("2022-09-11", "m").astype(int)


def test_every_ring_transfer_is_found(world):
    _, t = world
    assert t.notes["ring transfers not found"] == 0
    assert t.laundering[t.ring >= 0].all() and set(t.ring_kinds) == {"fan-in", "fan-out", "cycle"}
    for i, kind in enumerate(t.ring_kinds):
        rows = np.flatnonzero(t.ring == i)
        if kind == "fan-in":
            assert len(set(t.dst[rows].tolist())) == 1 and len(set(t.src[rows].tolist())) == len(rows)


def test_exchange_rates_come_back_from_the_file(world):
    (trans, _), t = world
    df = data.pl.read_csv(trans, has_header=False, skip_rows=1, new_columns=data.COLS,
                          schema_overrides=data.SCHEMA)
    for cur, rate in data.usd_rates(df).items():
        assert rate == pytest.approx(1 / toy.PER_USD[cur], rel=0.01)
    assert t.usd[t.ring >= 0].min() > 8500 and t.usd[t.ring >= 0].max() < 10500


def test_tiny_bitcoin_exchanges_still_give_a_rate():
    rows = [(0.000024, "Bitcoin", 0.29, "US Dollar"), (0.19, "US Dollar", 0.000016, "Bitcoin"),
            (0.000242, "Bitcoin", 2.87, "US Dollar")]
    df = data.pl.DataFrame(rows, schema=["amount_rec", "cur_rec", "amount_paid", "cur_paid"], orient="row")
    assert data.usd_rates(df)["Bitcoin"] == pytest.approx(11880, rel=0.01)


def test_leading_zeros_and_identical_rows(tmp_path):
    row = "2022/09/01 00:05,010,8A,0100,8B,5.00,US Dollar,5.00,US Dollar,ACH,1"
    other = row.replace(",010,", ",10,")
    (tmp_path / "t.csv").write_text("\n".join([data.HEADER, row, row, other]) + "\n")
    (tmp_path / "p.txt").write_text(f"BEGIN LAUNDERING ATTEMPT - STACK\n{row}\nEND LAUNDERING ATTEMPT\n")
    t = data.load(tmp_path / "t.csv", tmp_path / "p.txt", "2022-09-10")
    assert sorted(t.accounts) == ["0100_8B", "010_8A", "10_8A"]
    assert (t.ring >= 0).sum() == 1  # one listed transfer claims one of the two identical rows


def test_wrong_columns_are_refused(tmp_path):
    (tmp_path / "t.csv").write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="Unexpected columns"):
        data.load(tmp_path / "t.csv", tmp_path / "t.csv", "2022-09-10")


def test_reading_in_small_pieces_gives_the_same_transfers(world):
    files, whole = world
    pieces = data.load(*files, "2022-09-10", block_bytes=10_000)
    for name in ("ts", "src", "dst", "usd", "laundering", "ring", "accounts", "bank", "ach"):
        assert np.array_equal(getattr(whole, name), getattr(pieces, name)), name
    assert whole.notes == pieces.notes
