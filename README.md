# Undertow

**When a money-laundering alert fires, how much of the ring does the investigator actually see?**

Most projects score each transfer as right or wrong. An investigator doesn't work that way: they open a
case and try to understand a group of accounts. If a ring has 12 accounts and the case shows 3, the alert
was "correct" and the case still failed. Undertow measures that.

![The case screen after a decision: the case caught 12 of a ring's 16 accounts, and dotted lines show the 4 it
missed](docs/case-screen.jpg)

## Result

One final run on LI-Medium, a dataset never used while building: 28.8 million transfers, 366 rings.

| How 50 cases a day are chosen | Share of a ring its best case shows | Cases with laundering |
|---|---|---|
| Biggest first | 5.9% | 47 of 800 |
| Simple red flags | 14.9% | 99 of 800 |
| **LightGBM** | **37.3%** (95% range 32.8 to 41.8) | **248 of 800** |

At 140 cases a day, the main test set in advance, the model reaches 40.5% against 19.9% for the red flags.

**What it can't do:** more than half of the rings are still never touched, and two kinds stay almost invisible. The
data is synthetic, and every dataset comes from the same generator, so this says nothing yet about a real bank.
Failed ideas and full details are in [the plan](docs/PLAN.md), raw outputs in [docs/results](docs/results).

A case is a reason to look closer. It is not proof that anyone did anything wrong.

## Run it

```
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m undertow --toy     # made-up data, checks that everything works
.venv\Scripts\python -m pytest
```

For the real run, download `HI-Small_Trans.csv` (476 MB) and `HI-Small_Patterns.txt` (0.3 MB) from
[IBM Transactions for Anti Money Laundering](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml)
into `data/raw`, unzip them if needed, then run `.venv\Scripts\python -m undertow`. The final test uses the
`LI-Medium` files (3 GB) from the same page.

## The case screen

```
.venv\Scripts\python -m undertow.export LI-Medium 16     # or: HI-Small 10
.venv\Scripts\python -m undertow.desk                     # then open http://127.0.0.1:8010
```

Each day has its 50 cases in the model's order. A case shows its money as a depth chart (deeper blue where more
money passed), a replay of the payments, why the model opened it, and the payments themselves. The investigator
adds a note and closes it, or starts a review. Every change is kept. Because the data is synthetic, closing a case
unlocks the truth: which payments were laundering, and which part of the ring the case missed.

## How it works

1. **Load** (`data.py`): one ID per bank and account, all amounts in US dollars, rows that would mislead removed.
2. **Rules** (`rules.py`): many accounts paying one, one paying many, and money returning to its start.
3. **Cases** (`cases.py`, `replay.py`): overlapping hits become one case, replayed day by day with no view of the
   future.
4. **Ranking** (`features.py`, `learn.py`, `rank.py`): a LightGBM model decides which 50 cases are opened each day.
   It never sees the payment format, which gives away most of the laundering in this data.
5. **Growth** (`grow.py`): each evening, open cases add new transfers around them.
6. **Score** (`score.py`): how much of each ring the opened cases show.
7. **Case screen** (`reasons.py`, `export.py`, `desk.py`, `web/`): reasons come from the model's own score, split
   by feature. Answers are stored apart and only sent after a decision.

Only training, scoring and the export read the answers. Finding, ranking and explaining cases never do.

Every threshold is in `config.toml`. To compare versions:
`python -m undertow.compare 1-10 configs/step4.toml config.toml --set LI-Small`.
The model in `models` was trained on HI-Small and LI-Small, so only LI-Medium gives it a fair score.

## What the scores mean

| Score | Meaning |
|---|---|
| Best case | Share of a ring's accounts visible in the single best case |
| Focus | Share of that case's transfers that belong to the ring |
| Anywhere | Share of the ring's accounts seen across all opened cases |
| Transfers to read | The work the team has to do to get there |

Best case means little without focus: one giant case holding everything scores 100%.

## Data

Altman et al., *Realistic Synthetic Financial Transactions for Anti-Money Laundering Models*, NeurIPS 2023
([arXiv:2306.16424](https://arxiv.org/abs/2306.16424)), under the Community Data License Agreement – Sharing 1.0.
The data is synthetic and is not included here.
