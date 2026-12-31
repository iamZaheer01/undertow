"""The site has to work from plain files, and every number on it has to match a saved result."""

import json
import re
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from undertow import desk, site

WEB = Path(__file__).parent.parent / "web"
RESULT = (Path(__file__).parent.parent / "docs/results/step5_LI-Medium.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def cases(tmp_path_factory):
    path = tmp_path_factory.mktemp("site") / "cases.db"
    with sqlite3.connect(path) as db:
        db.executescript("CREATE TABLE cases (id TEXT, day TEXT, place INT, pattern TEXT, body TEXT);"
                         "CREATE TABLE answers (id TEXT, body TEXT); CREATE TABLE about (body TEXT);")
        for case, day in (("0901-01", "2022-09-01"), ("0901-02", "2022-09-01"), ("0902-01", "2022-09-02")):
            body = '{"transfers": [[0, 0, 1, 5]]}'
            db.execute("INSERT INTO cases VALUES (?,?,1,'loop',?)", (case, day, body))
            db.execute("INSERT INTO answers VALUES (?,?)", (case, '{"laundering": [0], "ring": null}'))
        db.execute("INSERT INTO about VALUES (?)", ('{"set": "Toy", "export": "abc"}',))
    return path


def test_every_case_is_written_once_and_answers_stay_apart(cases, tmp_path):
    assert site.write(cases, tmp_path, "0901-01", [], ["0902-01"]) == 3
    listed = json.loads((tmp_path / "days.json").read_text())
    assert [[c["id"] for c in d["cases"]] for d in listed["days"]] == [["0901-01", "0901-02"], ["0902-01"]]
    for d in listed["days"]:
        full = json.loads((tmp_path / f"{d['day']}.json").read_text())
        assert list(full) == [c["id"] for c in d["cases"]]
        assert list(json.loads((tmp_path / f"answers/{d['day']}.json").read_text())) == list(full)
        assert "laundering" not in json.dumps(full) + json.dumps(d)
    assert set(json.loads((tmp_path / "home.json").read_text())["cases"]) == {"0901-01", "0902-01"}


def test_a_front_page_case_that_does_not_exist_is_refused(cases, tmp_path):
    keep = tmp_path / "days.json"
    keep.write_text("old")
    with pytest.raises(ValueError, match="0909-09"):
        site.write(cases, tmp_path, "0909-09", [], [])
    assert keep.read_text() == "old"  # nothing is thrown away before the check


def test_the_same_page_runs_with_and_without_the_server(cases, tmp_path):
    assert "SERVER = false" in (WEB / "source.js").read_text()
    client = TestClient(desk.create_app(cases, tmp_path / "d.db"))
    assert "SERVER = true" in client.get("/source.js").text
    assert "javascript" in client.get("/source.js").headers["content-type"]
    assert client.get("/").status_code == client.get("/desk.html").status_code == 200


def test_a_decisions_file_from_the_first_version_still_opens(cases, tmp_path):
    old = tmp_path / "old.db"
    with sqlite3.connect(old) as db:
        db.execute("CREATE TABLE decisions (n INTEGER PRIMARY KEY, dataset TEXT, id TEXT, status TEXT, "
                   "note TEXT, at TEXT)")
        db.execute("INSERT INTO decisions VALUES (1, 'Toy', '0901-01', 'cleared', 'mine', '2026')")
    desk.create_app(cases, old)
    client = TestClient(desk.create_app(cases, old))  # opening it twice is fine
    assert [d["closed"] for d in client.get("/api/days").json()["days"]] == [0, 0]
    decided = client.post("/api/cases/0901-01/decision", json={"status": "reported"})
    assert decided.json()["status"] == "reported"
    with sqlite3.connect(old) as db:
        assert db.execute("SELECT note FROM decisions WHERE n = 1").fetchone() == ("mine",)


def test_front_page_results_match_the_saved_run():
    script = (WEB / "home.js").read_text(encoding="utf-8")
    for load in (50, 140):
        part = RESULT.split(f"=== {load} cases a day ===")[1].split("===")[0]
        saved = {n: [float(x) for x in v] for n, *v in re.findall(
            r"^(\S+\.toml): best case ([\d.]+)% \(95% range ([\d.]+)% to ([\d.]+)%\)", part, re.M)}
        line = re.search(rf"^  {load}: (.+)$", script, re.M)[1]
        rows = re.findall(r'", ([\d., ]+)\]', line)
        shown = [[float(x) for x in re.findall(r"[\d.]+", row)] for row in rows]
        assert shown == [saved[f] for f in ("configs/step1.toml", "configs/step4.toml", "config.toml")]


def test_front_page_counts_match_the_cases():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    listed = json.loads((WEB / "data/days.json").read_text(encoding="utf-8"))
    cases = sum(len(d["cases"]) for d in listed["days"])
    dirty = sum(bool(a["laundering"]) for f in (WEB / "data/answers").glob("*.json")
                for a in json.loads(f.read_text()).values())
    about = listed["about"]
    shown = re.findall(r"<li><strong>([\d,%]+)</strong>", page)
    model = RESULT.split("=== 50 cases a day ===")[1].split("\nconfig.toml: ")[1]
    rings, touched = map(int, re.search(r"(\d+) rings, (\d+) touched", model).groups())
    assert shown == [f"{about['transfers']:,}", f"{sum(d['possible'] for d in about['days']):,}", str(cases),
                     str(dirty), f"{1 - dirty / cases:.0%}", str(rings - touched), "0"]


def test_pages_only_link_to_files_that_exist():
    for page in WEB.glob("*.html"):
        for link in re.findall(r'(?:href|src)="([^"#?]+)"', page.read_text(encoding="utf-8")):
            if not link.startswith("https://"):
                assert (WEB / link).exists(), f"{page.name}: {link}"
