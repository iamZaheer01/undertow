"""Write the cases as plain files, so the site works without a server.

python -m undertow.site          reads data/cases.db, writes web/data/

Each day is one file and is only fetched when someone opens it. The answers sit in separate files, which
the page fetches after a case has been closed.
"""

import argparse
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

# The cases on the front page, picked by hand to be clear examples. The page says so.
HERO = "0902-02"                                                # shows 11 of a ring's 24 accounts
SHAPES = ("0912-15", "0913-13", "0912-01")                      # many pay one, one pays many, a loop
QUIZ = ("0906-01", "0901-07", "0902-34", "0910-11", "0901-46")  # some are laundering, some are false alarms
NOTICE = """These files hold cases built from the IBM synthetic anti-money-laundering data (LI-Medium).
Every account and payment is made up. No real person or bank is in them.

Source:  https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml
Licence: Community Data License Agreement, Sharing, Version 1.0 (https://cdla.dev/sharing-1-0/)

The code that made these files is under the MIT licence. These files stay under the licence above.
"""


def write(cases, out, hero=HERO, shapes=SHAPES, quiz=QUIZ):
    with closing(sqlite3.connect(cases)) as db:
        db.row_factory = sqlite3.Row
        about = json.loads(db.execute("SELECT body FROM about").fetchone()["body"])
        rows = [dict(r) for r in db.execute("SELECT * FROM cases ORDER BY day, place")]
        answers = {r["id"]: json.loads(r["body"]) for r in db.execute("SELECT * FROM answers")}
    full = {r["id"]: r | json.loads(r["body"]) for r in rows}
    for r in [*full.values(), *rows]:
        del r["body"]
    shown = [hero, *shapes, *quiz]
    if missing := [c for c in shown if c not in full]:
        raise ValueError(f"Front page cases not in {cases}: {missing}. Pick others in undertow/site.py")

    shutil.rmtree(out, ignore_errors=True)
    (out / "answers").mkdir(parents=True)

    def save(name, body):
        (out / name).write_text(json.dumps(body, separators=(",", ":")), encoding="utf-8", newline="\n")

    days = {}
    for r in rows:
        days.setdefault(r["day"], []).append(r)
    save("days.json", {"about": about, "days": [{"day": d, "cases": c} for d, c in days.items()]})
    for day, listed in days.items():
        save(f"{day}.json", {c["id"]: full[c["id"]] for c in listed})
        save(f"answers/{day}.json", {c["id"]: answers[c["id"]] for c in listed})
    save("home.json", {"hero": hero, "shapes": shapes, "quiz": quiz,
                       "cases": {c: full[c] | {"answer": answers[c]} for c in shown}})
    (out / "LICENSE.txt").write_text(NOTICE, encoding="utf-8", newline="\n")
    return len(rows)


def main():
    ap = argparse.ArgumentParser(prog="undertow.site")
    ap.add_argument("--cases", default="data/cases.db")
    ap.add_argument("--out", default="web/data")
    a = ap.parse_args()
    out = Path(a.out)
    # The folder is replaced, so make sure it is one of ours.
    if out.exists() and not (out / "days.json").exists():
        ap.exit(1, f"{out} is not a folder made by this command, so it was left alone.\n")
    n = write(a.cases, out)
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"{n} cases written to {out}, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
