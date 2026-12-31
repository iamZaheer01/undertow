import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import replace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from helpers import transfers

from undertow import data, desk, export, features, grow, learn, reasons, replay, toy
from undertow.cases import DAY, Case

from test_replay import CFG  # isort: skip


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """A small bank, a model trained on it, and the export the screen reads."""
    folder = tmp_path_factory.mktemp("desk")
    t = data.load(*toy.write(folder, n_accounts=800, n_transfers=6000, seed=4), "2022-09-10")
    models = learn.train(*learn.examples(t, CFG))
    team, first = replay.Desk(t, CFG), []
    for day, found in replay.days(t, CFG):
        x = features.table(t, day, found)
        chosen = team.evening(day, found, np.mean([m.predict(x) for m in models], 0) if found else [])
        if chosen:
            why = reasons.explain(models, t, day, [found[c] for c in chosen])
            first += [(day, i + 1, found[c], w) for i, (c, w) in enumerate(zip(chosen, why, strict=True))]
    export.save(folder / "cases.db", "Toy", t, first, team.opened)
    return folder / "cases.db", t, models, first, team.opened


@pytest.fixture
def client(world, tmp_path):
    return TestClient(desk.create_app(world[0], tmp_path / "decisions.db"))


def rows(path, sql):
    with closing(sqlite3.connect(path)) as db:
        return db.execute(sql).fetchall()


def test_every_opened_case_is_exported_exactly(world):
    path, t, _, _, opened = world
    saved = rows(path, "SELECT body, transfers, accounts, usd FROM cases ORDER BY rowid")
    assert len(saved) == len(opened) > 10
    for (body, n, accounts, usd), case in zip(saved, opened, strict=True):
        body = json.loads(body)
        assert (n, accounts) == (len(case.rows), len(body["accounts"]))
        assert usd == pytest.approx(t.usd[case.rows].sum())
        got = [(m, body["accounts"][a], body["accounts"][b]) for m, a, b, _ in body["transfers"]]
        assert got == [(t.ts[r], t.accounts[t.src[r]], t.accounts[t.dst[r]]) for r in case.rows]
        assert got == sorted(got, key=lambda x: x[0])  # the screen replays them in this order


def test_the_answers_match_the_data(world):
    path, t, _, _, opened = world
    touched = 0
    for (body,), case in zip(rows(path, "SELECT body FROM answers ORDER BY rowid"), opened, strict=True):
        a = json.loads(body)
        assert a["laundering"] == [i for i, r in enumerate(case.rows) if t.laundering[r]]
        if a["ring"]:
            touched += 1
            shown = [x for x, yes in zip(a["ring"]["transfers"], a["ring"]["shown"], strict=True) if yes]
            assert 0 < len(shown) <= len(case.rows)
            assert a["ring"]["seen"] == len({n for x in shown for n in x[1:3]}) <= len(a["ring"]["accounts"])
    assert touched > 3


def test_cases_do_not_contain_the_answer(world):
    path, t, models, first, _ = world
    for (body,) in rows(path, "SELECT body FROM cases"):
        assert set(json.loads(body)) == {"accounts", "hub", "transfers", "added", "why"}
    lied = replace(t, laundering=~t.laundering, ring=np.zeros_like(t.ring))
    day = first[0][0]
    found = [c for d, _, c, _ in first if d == day]
    expected = [w for d, _, _, w in first if d == day]
    assert reasons.explain(models, lied, day, found) == expected


def test_every_sentence_is_true_of_the_payments(world):
    """Recounts each number in each sentence the slow way."""
    _, t, models, _, _ = world
    checked = Counter()
    for day, found in replay.days(t, CFG):
        table = features.table(t, day, found)
        for case, row in zip(found, table, strict=True):
            v = reasons.facts(t, day, case, row)
            pays = [(int(t.src[r]), int(t.dst[r])) for r in case.rows]
            people = {a for p in pays for a in p}
            out = {a: {y for x, y in pays if x == a} for a in people}
            into = {a: {x for x, y in pays if y == a} for a in people}
            recent = [r for r in range(len(t)) if day - 3 <= t.ts[r] // DAY <= day]
            for group in reasons.GROUPS:
                text = reasons.sentence(group, v)
                n = [int(x) for x in re.findall(r"\d+", text)]
                if "went round in a loop" in text:
                    kind = "loop"
                    ok = n[0] == len(pays) and all(len(out[a]) == len(into[a]) == 1 for a in people)
                elif text.startswith("Loops of money"):
                    kind, ok = "loops", n[:2] == [len(pays), len(people)]
                elif text.startswith("One account was paid by") and v["fan_in"] and v["fan_out"]:
                    kind = "both"
                    ok = any(len(into[a]) == n[0] and any(len(out[b]) == n[1] for b in people
                             if (b == a) == ("It paid" in text)) for a in people)
                elif text.startswith("One account was paid by"):
                    kind, ok = "fan in", max(map(len, into.values())) == n[0]
                elif text.startswith("One account paid"):
                    kind, ok = "fan out", max(map(len, out.values())) == n[0]
                elif text.startswith("There is one payment per partner"):
                    kind, ok = "once", n == [len(pays), len(people)] and len(people) == len(pays) + 1
                elif text.startswith("The central account"):
                    hub = grow.hub_of(t, case.rows)
                    touch = [r for r in recent if hub in (t.src[r], t.dst[r])]
                    kind, ok = "hub", n == [len(touch), len(set(touch) & set(case.rows.tolist()))]
                else:
                    continue
                assert ok, (text, pays)
                checked[kind] += 1
    assert {"loop", "fan in", "fan out", "once", "hub"} <= set(checked)


def test_two_accounts_are_not_described_as_one():
    # 0 pays 1, 2 and 3. 6 is paid by 3, 4 and 5. Merged into one case, nobody both collects and pays.
    t = transfers([(0, 0, 1, 5), (1, 0, 2, 5), (2, 0, 3, 5), (3, 3, 6, 5), (4, 4, 6, 5), (5, 5, 6, 5)])
    t.bank = np.zeros(7, int)
    case = Case(np.arange(6), np.arange(len(t.accounts)), ("fan_in", "fan_out"), 0, 0.0)
    row = np.array([float(n in ("fan_in", "fan_out")) for n in features.NAMES])
    text = reasons.sentence("pattern", reasons.facts(t, int(t.ts[0] // DAY), case, row))
    assert text == "One account was paid by 3 others. Another account paid 3."


def test_changed_cases_do_not_inherit_old_decisions(world, tmp_path):
    path, t, _, first, opened = world
    before = TestClient(desk.create_app(path, tmp_path / "d.db"))
    day = before.get("/api/days").json()["days"][0]["day"]
    case = before.get("/api/cases", params={"day": day}).json()[0]["id"]
    before.post(f"/api/cases/{case}/decision", json={"status": "cleared"})
    export.save(tmp_path / "other.db", "Toy", t, first[1:], opened[1:])
    after = TestClient(desk.create_app(tmp_path / "other.db", tmp_path / "d.db"))
    assert all(d["closed"] == 0 for d in after.get("/api/days").json()["days"])
    assert before.get(f"/api/cases/{case}").json()["status"] == "cleared"


def test_reasons_add_up_to_the_score(world):
    _, t, models, first, _ = world
    day = first[0][0]
    x = features.table(t, day, [c for d, _, c, _ in first if d == day])
    names = [n for group in reasons.GROUPS.values() for n in group]
    assert sorted(names) == sorted(features.NAMES)  # every feature is explained, once
    base = np.mean([m.predict(x, pred_contrib=True)[:, -1] for m in models], 0)
    raw = np.mean([m.predict(x, raw_score=True) for m in models], 0)
    assert base + sum(reasons.push(models, x).values()) == pytest.approx(raw)


def test_the_queue_is_in_the_order_the_model_chose(client):
    days = client.get("/api/days").json()["days"]
    queue = client.get("/api/cases", params={"day": days[0]["day"]}).json()
    assert [c["place"] for c in queue] == list(range(1, days[0]["cases"] + 1))
    assert {c["status"] for c in queue} == {"open"}


def test_decisions_are_kept_and_never_overwritten(world, client, tmp_path):
    day = client.get("/api/days").json()["days"][0]["day"]
    case = client.get("/api/cases", params={"day": day}).json()[0]["id"]
    for status, note in (("review", ""), ("reported", " same amount each time "), ("open", "reopened")):
        client.post(f"/api/cases/{case}/decision", json={"status": status, "note": note})
    # A new server over the same file still knows everything.
    again = TestClient(desk.create_app(world[0], tmp_path / "decisions.db")).get(f"/api/cases/{case}").json()
    assert again["status"] == "open"
    assert [h["status"] for h in again["history"]] == ["review", "reported", "open"]
    assert again["history"][1]["note"] == "same amount each time"


def test_the_answer_stays_hidden_until_the_case_is_closed(client):
    day = client.get("/api/days").json()["days"][0]["day"]
    case = client.get("/api/cases", params={"day": day}).json()[0]["id"]
    answer = f"/api/cases/{case}/answer"
    assert client.get(answer).status_code == 403
    client.post(f"/api/cases/{case}/decision", json={"status": "review"})
    assert client.get(answer).status_code == 403
    client.post(f"/api/cases/{case}/decision", json={"status": "cleared"})
    assert set(client.get(answer).json()) == {"laundering", "ring"}
    assert client.get("/api/days").json()["days"][0]["closed"] == 1


def test_bad_requests_are_refused(client):
    day = client.get("/api/days").json()["days"][0]["day"]
    case = client.get("/api/cases", params={"day": day}).json()[0]["id"]
    assert client.get("/api/cases/nope").status_code == 404
    assert client.post("/api/cases/nope/decision", json={"status": "review"}).status_code == 404
    assert client.post(f"/api/cases/{case}/decision", json={"status": "guilty"}).status_code == 422
    assert client.get(f"/api/cases/{case}").json()["history"] == []
    assert client.get("/api/days", headers={"host": "evil.example"}).status_code == 400
