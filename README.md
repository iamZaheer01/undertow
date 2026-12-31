# Undertow

[![Tests](https://github.com/iamZaheer01/undertow/actions/workflows/site.yml/badge.svg?branch=main)](https://github.com/iamZaheer01/undertow/actions/workflows/site.yml)

**When a money-laundering alert fires, how much of the ring does the investigator actually see?**

**[Open the live site](https://iamzaheer01.github.io/undertow/)** and work through 800 cases in your browser.

Most projects score each transfer as right or wrong. An investigator doesn't work that way: they open a
case and try to understand a group of accounts. If a ring has 12 accounts and the case shows 3, the alert
was "correct" and the case still failed. Undertow measures that.

![The case desk after a decision: the case caught 11 of a ring's 24 accounts, and dashed lines show the 13 it
missed](docs/case-screen.jpg)

## Result

One final run on LI-Medium, a dataset never used while building: 28.8 million transfers, 366 rings.

| How 50 cases a day are chosen | Share of a ring its best case shows | Cases with laundering |
|---|---|---|
| Biggest first | 5.9% | 47 of 800 |
| Simple red flags | 14.9% | 99 of 800 |
| **LightGBM** | **37.3%** (95% range 32.8 to 41.8) | **248 of 800** |

The model and the red flags also let open cases grow, and the model searches with a wider net. Biggest first does
neither, so its gap is not down to ranking alone.

At 140 cases a day, the main test set in advance, the model reaches 40.5% against 19.9% for the red flags.

**What it can't do:** more than half of the rings are still never touched, and two kinds stay almost invisible. The
data is synthetic, and every dataset comes from the same generator, so this says nothing yet about a real bank.
Failed ideas and full details are in [the plan](docs/PLAN.md), raw outputs in [docs/results](docs/results).

A case is a reason to look closer. It is not proof that anyone did anything wrong.

## Run it

Needs Python 3.11 or newer.

```
python -m venv .venv
.venv\Scripts\activate            # on Mac or Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m undertow --toy          # made-up data, checks that everything works
python -m pytest
```

The published result needs `LI-Medium_Trans.csv` (3 GB) and `LI-Medium_Patterns.txt` from
[IBM Transactions for Anti Money Laundering](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml)
in `data/raw`. This repeats it in about five minutes:

```
python -m undertow.compare 1-16 configs/step4.toml config.toml configs/step1.toml --set LI-Medium --per-day 140 50
```

`HI-Small` and `LI-Small` are quicker to try, but the model was trained on them, so their scores are flattering. The
program says so when you use them.

## The site and the case desk

The site in `web/` has all 800 cases from the final test and needs no data or server of its own:

```
python -m http.server 8011 --directory web      # then open http://127.0.0.1:8011
```

The front page explains the result and has five cases to judge. The desk has each day's 50 cases in the model's order.
A case shows its money as a depth chart (deeper blue where more money passed), a replay of the payments, why the
model opened it, and the payments themselves. You add a note and close it, or start a review. Because the data is
synthetic, closing a case unlocks the truth: which payments were laundering, and which part of the ring was missed.

Run this way, decisions stay in your browser. To keep them in a database instead, or to use other data:

```
python -m undertow.export LI-Medium     # finds the cases, saves them in data/cases.db
python -m undertow.desk                 # the same pages, with decisions saved in data/decisions.db
python -m undertow.site                 # rewrites the plain files in web/data
```

## How it works

1. **Load** (`data.py`): one ID per bank and account, all amounts in US dollars, rows that would mislead removed.
2. **Rules** (`rules.py`): many accounts paying one, one paying many, and money returning to its start.
3. **Cases** (`cases.py`, `replay.py`): overlapping hits become one case, replayed day by day with no view of the
   future.
4. **Ranking** (`features.py`, `learn.py`, `rank.py`): a LightGBM model decides which 50 cases are opened each day.
   It never sees the payment format, which gives away most of the laundering in this data.
5. **Growth** (`grow.py`): each evening, open cases add new transfers around them.
6. **Score** (`score.py`): how much of each ring the opened cases show.
7. **Case desk** (`reasons.py`, `export.py`, `site.py`, `desk.py`, `web/`): reasons come from the model's own score,
   split by feature, and each number in them is counted from the case. Answers are stored apart and only fetched after
   a decision. On the plain site they are still public files, so it is a demo, not an exam.

Only training, scoring and the export read the answers. Finding, ranking and explaining cases never do.

Every threshold is in `config.toml`. To compare versions:
`python -m undertow.compare 1-10 configs/step4.toml config.toml --set LI-Small`.
LI-Medium is now used up too. A new version needs an untouched dataset, such as HI-Medium, for its final test.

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
The full data is synthetic and is not included here. The 800 cases in `web/data` are built from it and stay under that
same licence. The code is MIT.
