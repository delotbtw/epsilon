import copy
import json
import re
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from seed import validate
from tests.conftest import S1_FIXED
from tests.helpers import (
    ALL_REPEATED,
    NO_ATTEMPTS,
    NOT_CHECKED,
    ROOT,
    count_attempts,
    marks,
    score_after,
    score_vals,
    weak_numbers,
)


def test_ac1_index_sections_status_and_links(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Пределы" in r.text and "Производная" in r.text
    assert r.text.count("Не проверена") == 2
    assert 'href="/test/1"' in r.text
    assert 'href="/test/2"' in r.text
    assert 'href="/results/1"' not in r.text


def test_ac1_test_root_redirects_to_index(client):
    r = client.get("/test", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/"


def test_ac2_s1_redirect_and_topic_results(client, submit_s1):
    r = submit_s1(client)
    assert r.status_code == 303
    assert r.headers["location"] == "/results/1"
    page = client.get("/results/1")
    assert page.status_code == 200
    assert score_vals(page.text)[0] == "67%"
    assert score_after(page.text, "№1. Предел последовательности") == "50%"
    assert score_after(page.text, "№2. Замечательные пределы") == "100%"
    assert weak_numbers(page.text, "Что повторять в теме") == [1]


def test_ac2_summary_and_index_after_s1(client, submit_s1):
    submit_s1(client)
    page = client.get("/results")
    assert page.status_code == 200
    assert score_after(page.text, "Пределы") == "67%"
    assert score_after(page.text, "Производная") == "—"
    assert weak_numbers(page.text) == [1]
    index = client.get("/")
    assert score_after(index.text, "Пределы") == "67%"
    assert 'href="/results/1"' in index.text
    assert index.text.count("Не проверена") == 1


def test_ac3_data_survives_app_restart(db_path, submit_s1):
    first = TestClient(create_app(db_path))
    submit_s1(first)
    before = weak_numbers(first.get("/results/1").text, "Что повторять в теме")
    sid = first.cookies.get("sid")
    assert sid and before == [1]

    second = TestClient(create_app(db_path))
    second.cookies.set("sid", sid)
    page = second.get("/results/1")
    assert page.status_code == 200
    assert score_vals(page.text)[0] == "67%"
    assert weak_numbers(page.text, "Что повторять в теме") == before


def test_ac4_new_client_and_reset_see_no_data(client, db_path, submit_s1):
    submit_s1(client)
    stranger = TestClient(create_app(db_path))
    assert NO_ATTEMPTS in stranger.get("/results").text
    assert NOT_CHECKED in stranger.get("/results/1").text

    old_sid = client.cookies.get("sid")
    r = client.post("/reset", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/"
    assert client.cookies.get("sid") != old_sid
    assert NO_ATTEMPTS in client.get("/results").text
    assert NOT_CHECKED in client.get("/results/1").text


def test_ac5_card_marks_change_weak_list_and_retest_resets_only_topic(client, db_path, submit_s1):
    submit_s1(client)
    weak = lambda: weak_numbers(client.get("/results/1").text, "Что повторять в теме")

    r = client.post("/cards/1", data={"known": "1"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/tickets/1"
    assert weak() == [1]

    client.post("/cards/2", data={"known": "1"})
    assert weak() == []
    assert ALL_REPEATED in client.get("/results/1").text

    client.post("/cards/2", data={"known": "0"})
    assert weak() == [1]

    client.post("/cards/2", data={"known": "1"})
    client.post("/cards/4", data={"known": "1"})
    assert weak() == []
    submit_s1(client)
    assert weak() == [1]
    assert marks(db_path) == {4: 1}


def test_ac6_empty_submit_rejected_without_attempt(client, db_path):
    r = client.post("/test/1", data={}, follow_redirects=False)
    assert r.status_code == 400
    assert "Ответь хотя бы на один вопрос" in r.text
    assert count_attempts(db_path) == 0


def test_ac6_foreign_topic_question_only_rejected(client, db_path):
    r = client.post("/test/1", data={"q_4": "0"}, follow_redirects=False)
    assert r.status_code == 400
    assert "Ответь хотя бы на один вопрос" in r.text
    assert count_attempts(db_path) == 0


def test_ac6_invalid_value_ignored_valid_kept(client, db_path):
    r = client.post("/test/1", data={"q_1": "x", "q_2": "1"}, follow_redirects=False)
    assert r.status_code == 303
    assert count_attempts(db_path) == 1


def test_ac6_partial_submit_unanswered_subtopic_dashed(client):
    r = client.post("/test/1", data={"q_1": "0"}, follow_redirects=False)
    assert r.status_code == 303
    page = client.get("/results/1").text
    assert score_after(page, "№1. Предел последовательности") == "100%"
    assert score_after(page, "№2. Замечательные пределы") == "—"
    assert weak_numbers(page, "Что повторять в теме") == []
    assert ALL_REPEATED in page


def test_ac7_unknown_and_malformed_objects_return_html_404(client):
    for r in (
        client.get("/tickets/999"),
        client.get("/test/99"),
        client.get("/results/99"),
        client.post("/cards/999", data={"known": "1"}),
        client.get("/tickets/abc"),
        client.get("/tickets/99999999999999999999"),
    ):
        assert r.status_code == 404, r.request.url
        assert r.headers["content-type"].startswith("text/html"), r.request.url


@pytest.mark.parametrize("data", [{"known": "5"}, {}])
def test_ac7_bad_known_returns_html_400(client, data):
    r = client.post("/cards/1", data=data)
    assert r.status_code == 400
    assert r.headers["content-type"].startswith("text/html")


def test_ac8_validate_and_cli_check(sample_data, tmp_path):
    assert validate(sample_data) == []

    broken = copy.deepcopy(sample_data)
    ticket3 = next(t for t in broken["tickets"] if t["number"] == 3)
    ticket3["cards"] = []
    broken["tickets"][0]["questions"][0]["correct_index"] = 7
    assert len(validate(broken)) >= 2

    bad_file = tmp_path / "bad.json"
    bad_file.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
    bad = subprocess.run(
        [sys.executable, "seed.py", "--check", str(bad_file)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert bad.returncode == 1

    good_file = tmp_path / "good.json"
    good_file.write_text(json.dumps(sample_data, ensure_ascii=False), encoding="utf-8")
    good = subprocess.run(
        [sys.executable, "seed.py", "--check", str(good_file)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert good.returncode == 0


def test_ac9_previous_attempt_shown_only_after_second_check(client, submit_s1):
    submit_s1(client)
    assert "Прошлая проверка" not in client.get("/results/1").text
    assert submit_s1(client, S1_FIXED).status_code == 303
    page = client.get("/results/1").text
    assert score_vals(page)[0] == "100%"
    assert "Прошлая проверка: 67%" in page


def test_ac10_mistakes_block_only_on_wrong_subtopic(client, submit_s1):
    submit_s1(client)
    page = client.get("/tickets/1").text
    m = re.search(r'<section class="mistakes">(.*?)</section>', page, re.S)
    assert m, "no mistakes block on /tickets/1"
    block = m.group(1)
    assert "Ошибки в последней проверке" in block
    assert "frac{n+1}{n}" in block
    assert "$0$" in block
    assert "неверно" in block
    outside = re.sub(r"<details.*?</details>", "", block, flags=re.S)
    assert "$1$" not in outside
    assert "frac{1}{n}" not in block
    for number in (2, 3):
        other = client.get("/tickets/%d" % number).text
        assert 'class="mistakes"' not in other
        assert "Ошибки в последней проверке" not in other


def test_ac11_sid_cookie_attributes(client):
    r = client.get("/")
    header = r.headers["set-cookie"]
    assert header.startswith("sid=")
    low = header.lower()
    assert "httponly" in low
    assert "samesite=lax" in low
    assert "max-age=31536000" in low


def test_ac11_card_marks_isolated_between_clients(client, db_path, submit_s1):
    other = TestClient(create_app(db_path))
    submit_s1(client)
    client.post("/cards/1", data={"known": "1"})
    client.post("/cards/2", data={"known": "1"})
    assert weak_numbers(client.get("/results/1").text, "Что повторять в теме") == []

    submit_s1(other)
    assert weak_numbers(other.get("/results/1").text, "Что повторять в теме") == [1]


def test_ac12_foreign_origin_rejected_with_html(client):
    r = client.post("/reset", headers={"Origin": "http://evil.example"}, follow_redirects=False)
    assert r.status_code == 403
    assert r.headers["content-type"].startswith("text/html")


def test_ac12_no_origin_and_same_origin_pass(client):
    assert client.post("/reset", follow_redirects=False).status_code == 303
    r = client.post("/reset", headers={"Origin": "http://testserver"}, follow_redirects=False)
    assert r.status_code == 303


V1_ATTEMPTS = """
CREATE TABLE attempts (
    id INTEGER PRIMARY KEY,
    sid TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE answers (
    attempt_id INTEGER NOT NULL REFERENCES attempts(id),
    question_id INTEGER NOT NULL,
    chosen_index INTEGER NOT NULL,
    is_correct INTEGER NOT NULL,
    PRIMARY KEY (attempt_id, question_id)
);
"""


def test_ac13_v1_database_migrated_old_attempt_ignored(db_path):
    con = sqlite3.connect(db_path)
    con.executescript("DROP TABLE answers; DROP TABLE attempts;" + V1_ATTEMPTS)
    con.execute("INSERT INTO attempts (id, sid, created_at) VALUES (1, 'old', '2026-01-01T00:00:00')")
    con.executemany(
        "INSERT INTO answers (attempt_id, question_id, chosen_index, is_correct) VALUES (1, ?, ?, ?)",
        [(1, 0, 1), (2, 0, 0)],
    )
    con.commit()
    con.close()

    client = TestClient(create_app(db_path))

    con = sqlite3.connect(db_path)
    columns = [row[1] for row in con.execute("PRAGMA table_info(attempts)")]
    con.close()
    assert "section_id" in columns

    client.cookies.set("sid", "old")
    index = client.get("/")
    assert index.status_code == 200
    assert index.text.count("Не проверена") == 2
    results = client.get("/results")
    assert results.status_code == 200
    assert NO_ATTEMPTS in results.text
