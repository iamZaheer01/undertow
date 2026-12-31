# Plan

## The question
With a fixed number of cases per day, how much of each laundering ring ends up in front of an investigator,
and does a learned ranking beat simple rules at it?

Either answer is worth publishing. If the rules win, the README says so.

## Traps in the data, and what we do
| Trap | What we do |
|---|---|
| After 10 September normal activity stops, and 655 of 1,108 transfers are laundering | Drop those days |
| Some transfers go to the same account | Drop them, or they look like loops |
| Amounts are in many currencies | Convert to US dollars using exchanges found in the file |
| Bank "010" becomes "10" if read as a number | Keep bank and account codes as text |
| Not all laundering belongs to a listed ring | Report ring scores and overall laundering separately |
| ACH payments are 12% of transfers but 85% of the laundering | Rules never read the format. Report any learned model with and without it |

## Seen in the transfers file (HI-Small, before any tuning)
Self-transfers and days after 10 September are removed: 4,486,418 transfers, 4,514 of them laundering.

- The two fan rules make 9,175 cases, and 430 hold any laundering.
- Opening 50 a day by rule weight, then dollar value, is a poor ranking: it picks huge ordinary accounts.
  The 500 opened cases hold 470,897 transfers, 899 of them laundering. One case alone has 168,769.
- Loops are rare: 300,000 random starting transfers gave 4. A loop is worth a close look.

## First real run (starting thresholds, nothing tuned, 18 seconds)
All 3,209 ring transfers were found in the main file. 301 of the 370 rings still have two or more transfers
after the clean-up. This run scored all ten days, so days 9-10 have been seen once in total, but no threshold was
chosen from them.

| Ring kind | Rings | Touched, 50 a day | Best case, 50 a day | Best case, every case opened |
|---|---|---|---|---|
| cycle | 52 | 23 | 43% | 45% |
| scatter-gather | 40 | 9 | 19% | 47% |
| gather-scatter | 43 | 11 | 17% | 44% |
| fan-in | 33 | 8 | 17% | 65% |
| fan-out | 37 | 7 | 12% | 52% |
| stack | 39 | 5 | 8% | 11% |
| random | 26 | 2 | 6% | 11% |
| bipartite | 31 | 0 | 0% | 5% |

## Why rings are missed (days 1-6 only)
- **Loops are the best signal.** 14 of 16 loops found were mostly laundering.
- **Short loops are skipped.** 10 of 29 cycle rings have only two hops, and our minimum is three.
- **Small fans are skipped.** 23 of 40 fan rings have fewer than 8 partners, our minimum.
- **Bipartite rings barely connect.** In the typical one, each account appears in a single transfer, so the
  transfers do not link the ring together. Pattern rules may never rebuild these. Say so in the results.
- **Ranking loses more than the rules do.** Fans are found, then buried under large ordinary accounts.

## Ranking test (step 3)
Each evening's cases use only transfers seen by then. 50 cases a day, none over 100 transfers. The rules that
find cases did not change, only the order in which cases are opened.

| Days | Used for | Biggest first | Red flags | Gain (95% range) |
|---|---|---|---|---|
| 1-6 | Designing the flags | 12.3% | 26.2% | +13.9 (8.2 to 19.6) |
| 7-8 | Choosing the ranking | 12.2% | 27.0% | +14.8 (9.6 to 20.3) |
| **9-10** | **Final test, run once** | **9.8%** | **24.8%** | **+15.0 (9.9 to 20.4)** |

The score is the average share of a ring's accounts in its best case. On the final days, 33 of 100 opened cases
held laundering instead of 15, and 235 of 1,714 transfers read were laundering instead of 63 of 4,350.

What the flags look for: partners paid once each, similar amounts, senders that are busy accounts, money arriving
over days, and a typical payment of $5,000 or more. The thresholds are in `config.toml`.

Limits:
- These numbers replace the 17% from the first run, which had no size limit and looked at all days at once.
- Rings that span two stretches of days are scored in the later one, as they stood by its last evening.
- `flags_usd` beat `flags` on days 7-8 by only 1.3 points, so the tie-break is not a proven choice.
- The flags fit how IBM's generator makes rings. Nothing here shows they would work at a real bank.
- Days 9-10 are now used up. Anything new needs an untouched dataset for its final test, such as LI-Small.

## Growing cases (step 4)
Each evening an open case adds its hub's new transfers for 96 hours, in both directions, plus any account linked to
at least three of the case's partners. Growth stops at 100 transfers.

| Version | HI-Small days 1-6 (design) | HI-Small days 7-8 (choice) | **LI-Small, all days (final, run once)** |
|---|---|---|---|
| Biggest first | 12.3% | 12.2% | **4.1%** |
| Red flags | 26.2% | 27.0% | **13.5%** |
| Red flags + growing | 30.3% | 32.1% | **15.2%** |

On LI-Small:
- **The ranking carries over.** Red flags gained 9.4 points over biggest first (95% range 4.5 to 15.0).
- **Growing helps a little and costs reading.** It gained 1.7 points (0.6 to 3.2), but the team reads 13,019 transfers
  instead of 9,194, and only 37 of the extra 3,825 are laundering.
- **Everything is harder when laundering is rarer.** 29 of 500 opened cases held any, and 86 of 105 rings were never
  touched. Finding the ring at all is now the bottleneck, not completing it.

Tried and dropped:
- **Two-hop loops:** best idea on days 1-6 (26.2% to 34.6%), worse on days 7-8 (27.0% to 25.5%).
- **Smaller fans:** a minimum of 5 or 6 partners crowded out better cases on days 1-6. A minimum of 7, tried
  together with two-hop loops, did worse on days 7-8.
- **Following for 120 hours:** 0.1 points better on days 7-8, a tie, and more to read.

The first attempt on LI-Small stopped while loading, before any score: Bitcoin had no exchange rate because tiny
exchanges were being ignored. That was fixed without looking at labels, and HI-Small results did not change.
LI-Small is now used up. The next final test needs HI-Medium or LI-Medium.

## Learned ranking (step 5)
**Terms of the final test, written before LI-Medium was opened:**
- Model: LightGBM trained on HI-Small and LI-Small, 21 features, no payment format. Settings are in `learn.py`.
- Compared with `configs/step4.toml` (red flags with growing cases). Main score: average best case over all rings.
- 140 cases a day. LI-Medium has about 2.8 times as many transfers a day as LI-Small, so this keeps the work per
  transfer the same as 50 a day there. 50 a day is reported as well.
- One run. Whatever it says goes in the README.

**Result on LI-Medium** (16 days, 28.8 million transfers, 366 rings, about 1 transfer in 1,900 is laundering):

| | Best case, 140 a day | Best case, 50 a day | Cases with laundering, 50 a day |
|---|---|---|---|
| Biggest first | 6.7% | 5.9% | 47 of 800 |
| Red flags with growing cases | 19.9% | 14.9% | 99 of 800 |
| **LightGBM** | **40.5%** | **37.3%** | **248 of 800** |

The model's gain over the red flags is 20.6 points at 140 a day (95% range 16.6 to 24.7).

How it was chosen:
| Version | HI-Small days 7-8, starting fresh | LI-Small |
|---|---|---|
| Red flags with growing cases | 27.5% | 15.2% |
| LightGBM, same cases as the red flags | 32.0% | 19.1% |
| LightGBM, fans from 5 partners and two-hop loops | 38.2% | 31.2% |
| LightGBM, fans from 4 partners (**chosen**) | 40.3% | 37.1% |
| LightGBM, fans from 3 partners | 43.0% | 34.3% |
| Cheating: from 5 partners, and shown the payment format | 40.1% | 34.2% |

Every model in this table was trained on HI-Small only. The final one was then trained on HI-Small and LI-Small.
Four partners did best on LI-Small and three did best on HI-Small, so that choice is not a proven one.

Most of the gain comes from the wider net. Small fans and two-hop loops swamped the red flags, but the model can
sort them. It mostly looks at the typical amount, the number of partners and whether each is paid only once.

Limits:
- Biggest first has neither growing cases nor the wider net, so it is a floor, not a like-for-like rival.
- LI-Medium is now used up. The next final test needs HI-Medium.
- 189 of 366 rings were never touched at 140 cases a day, and 208 at 50. Bipartite rings (0-1%) and random chains (3%) stay almost invisible.
- About two thirds of the 50 daily cases still hold no laundering.
- All the datasets come from the same IBM generator. This shows the model carries over to a new simulated bank, not
  to a real one.

## Steps
- [x] **1. Core:** loader, three rules, cases, scoring, checked against slow reference versions
- [x] **2. First real run:** check the traps above, then see which of the 8 ring kinds the rules reach
- [x] **3. Ranking:** designed on days 1-6, chosen on days 7-8, tested once on days 9-10
- [x] **4. Better cases:** open cases grow, and pick up the account next door (scatter-gather)
- [x] **5. Learned ranking:** LightGBM against the red flags, with the same daily limit.
      The paper's best F1 on HI-Small is 63.23% (per transfer, so not the same score as ours)
- [x] **6. Case screen:** the ring drawn as a graph, why the case opened, and its status. SQLite instead of the
  planned PostgreSQL: one user on one computer, and nothing extra to install
- [x] **7. Publish:** results and limits are public, and the site is live at https://iamzaheer01.github.io/undertow/

## Decisions
- **No Neo4j yet.** The search runs in memory with Numba. The case screen did not need it either: a case has at most 100 transfers.
- **Merge hits only when they mostly overlap.** Merging on any shared transfer put 8,800 of 20,000 made-up
  transfers in one case, which then scored 100% on every ring.
- **Loop searches have a step limit.** Searches that hit it are counted and printed. On LI-Medium that was
  14,976 of 28,751,258 searches. A loop hiding there would be missed.

## Checked after publishing
- **Reasons were wrong on some cases.** 248 of the 850 sentences checked on the 800 cases did not match their payments:
  overlapping loops described as one loop, two central accounts described as one, and payments counted as the central
  account's when they were not. The scores were never affected.
  Each number is now counted from the case, and a test recounts them all.
- **Training and test data do not overlap.** No ring payment and no ring account from HI-Small or LI-Small is in
  LI-Medium.
- **A growing case can change its centre.** In 9 of 484 cases another account became the busiest one, and the case then
  followed that. Holding the first centre changed the development scores by 0.1 points, so it was left alone.
