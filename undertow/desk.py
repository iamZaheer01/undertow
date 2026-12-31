"""The investigator's desk: a small web server for the case screen.

python -m undertow.desk          then open http://127.0.0.1:8010/desk.html

Cases come from `python -m undertow.export` and are never changed here. Decisions go into their own file,
one row per change, so nothing an investigator did is ever overwritten.
"""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

CLOSED = ("reported", "cleared")
WEB = Path(__file__).parent.parent / "web"


class Decision(BaseModel):
    status: Literal["open", "review", "reported", "cleared"]
    note: str = Field(default="", max_length=2000)


def create_app(cases="data/cases.db", decisions="data/decisions.db"):
    if not Path(cases).exists():
        raise FileNotFoundError(f"{cases} is missing. Make it with: python -m undertow.export LI-Medium")
    # Case names repeat between exports, so each decision remembers which export it was about.
    with closing(sqlite3.connect(cases)) as db:
        about = json.loads(db.execute("SELECT body FROM about").fetchone()[0])
    with closing(sqlite3.connect(decisions)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS decisions (n INTEGER PRIMARY KEY, export TEXT, id TEXT, "
                   "status TEXT, note TEXT, at TEXT)")
        # Files from the first version have no export column. Their rows are kept, but belong to no export.
        if "export" not in [c[1] for c in db.execute("PRAGMA table_info(decisions)")]:
            db.execute("ALTER TABLE decisions ADD COLUMN export TEXT")

    def read(sql, *values):
        with closing(sqlite3.connect(cases)) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(sql, values)]

    def history(case=None):
        with closing(sqlite3.connect(decisions)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT id, status, note, at FROM decisions WHERE export = ? ORDER BY n",
                              (about["export"],))
            return [dict(r) for r in rows if case in (None, r["id"])]

    def statuses():
        return {h["id"]: h["status"] for h in history()}  # later rows win

    def find(case):
        found = read("SELECT * FROM cases WHERE id = ?", case)
        if not found:
            raise HTTPException(404, f"There is no case {case}.")
        return found[0]

    app = FastAPI(title="Undertow")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.get("/api/days")
    def days():
        now, out = statuses(), {}
        for c in read("SELECT id, day FROM cases ORDER BY day"):
            d = out.setdefault(c["day"], {"day": c["day"], "cases": 0, "closed": 0})
            d["cases"] += 1
            d["closed"] += now.get(c["id"]) in CLOSED
        return {"about": about, "days": list(out.values())}

    @app.get("/api/cases")
    def queue(day: str):
        now = statuses()
        found = read("SELECT id, day, place, pattern, hub, accounts, transfers, usd FROM cases "
                     "WHERE day = ? ORDER BY place", day)
        return [c | {"status": now.get(c["id"], "open")} for c in found]

    @app.get("/api/cases/{case}")
    def one(case: str):
        found, past = find(case), history(case)
        return found | json.loads(found.pop("body")) | {
            "status": past[-1]["status"] if past else "open", "history": past}

    @app.post("/api/cases/{case}/decision")
    def decide(case: str, decision: Decision):
        find(case)
        with closing(sqlite3.connect(decisions)) as db, db:
            db.execute("INSERT INTO decisions (export, id, status, note, at) VALUES (?,?,?,?,?)", (
                about["export"], case, decision.status, decision.note.strip(),
                datetime.now(UTC).isoformat(timespec="seconds")))
        return {"status": decision.status, "history": history(case)}

    @app.get("/api/cases/{case}/answer")
    def answer(case: str):
        find(case)
        # A real investigator never gets this. Here it is known, but only after committing to a decision.
        if not any(h["status"] in CLOSED for h in history(case)):
            raise HTTPException(403, "Close the case first, then the answer is shown.")
        return json.loads(read("SELECT body FROM answers WHERE id = ?", case)[0]["body"])

    @app.get("/source.js")
    def source():
        """Tells the page to use this server instead of the plain files."""
        return Response("export const SERVER = true;\n", media_type="text/javascript",
                        headers={"cache-control": "no-store"})

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app


def main():
    ap = argparse.ArgumentParser(prog="undertow.desk")
    ap.add_argument("--cases", default="data/cases.db")
    ap.add_argument("--decisions", default="data/decisions.db")
    ap.add_argument("--port", type=int, default=8010)
    a = ap.parse_args()
    try:
        app = create_app(a.cases, a.decisions)
    except FileNotFoundError as e:
        ap.exit(1, f"{e}\n")
    print(f"The desk is open at http://127.0.0.1:{a.port}/desk.html", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
