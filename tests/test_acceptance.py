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
from tests.conftest import ROOT, S1_FIXED

NO_ATTEMPTS = "Сначала проверь хотя бы одну тему"
NOT_CHECKED = "Тема ещё не проверена"
ALL_REPEATED = "Все слабые подтемы повторены"


def _score_vals(html):
    found = re.findall(r'class="[^"]*\bscore-val\b[^"]*"[^>]*>\s*(.*?)\s*<', html, re.S)
    return [v.strip() for v in found]


def _score_after(html, label):
    start = html.index(label)
    m = re.search(r'class="[^"]*\bscore-val\b[^"]*"[^>]*>\s*(.*?)\s*<', html[start:], re.S)
    assert m, "no score-val after " + label
    return m.group(1).strip()


def _weak_numbers(html, heading="Что повторять"):
    section = html[html.rindex(heading):]
    return sorted({int(n) for n in re.findall(r'href="/tickets/(\d+)"', section)})


def _h2(html):
    return [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<h2[^>]*>(.*?)</h2>", html, re.S)]


def _count_attempts(db_path):
    con = sqlite3.connect(db_path)
    try:
        return con.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    finally:
        con.close()


def _marks(db_path):
    con = sqlite3.connect(db_path)
    try:
        return dict(con.execute("SELECT card_id, known FROM card_marks").fetchall())
    finally:
        con.close()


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
    assert _score_vals(page.text)[0] == "67%"
    assert _score_after(page.text, "№1. Предел последовательности") == "50%"
    assert _score_after(page.text, "№2. Замечательные пределы") == "100%"
    assert _weak_numbers(page.text, "Что повторять в теме") == [1]


def test_ac2_summary_and_index_after_s1(client, submit_s1):
    submit_s1(client)
    page = client.get("/results")
    assert page.status_code == 200
    assert _score_after(page.text, "Пределы") == "67%"
    assert _score_after(page.text, "Производная") == "—"
    assert _weak_numbers(page.text) == [1]
    index = client.get("/")
    assert _score_after(index.text, "Пределы") == "67%"
    assert 'href="/results/1"' in index.text
    assert index.text.count("Не проверена") == 1


def test_ac3_data_survives_app_restart(db_path, submit_s1):
    first = TestClient(create_app(db_path))
    submit_s1(first)
    before = _weak_numbers(first.get("/results/1").text, "Что повторять в теме")
    sid = first.cookies.get("sid")
    assert sid and before == [1]

    second = TestClient(create_app(db_path))
    second.cookies.set("sid", sid)
    page = second.get("/results/1")
    assert page.status_code == 200
    assert _score_vals(page.text)[0] == "67%"
    assert _weak_numbers(page.text, "Что повторять в теме") == before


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
    weak = lambda: _weak_numbers(client.get("/results/1").text, "Что повторять в теме")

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
    assert _marks(db_path) == {4: 1}


def test_ac6_empty_submit_rejected_without_attempt(client, db_path):
    r = client.post("/test/1", data={}, follow_redirects=False)
    assert r.status_code == 400
    assert "Ответь хотя бы на один вопрос" in r.text
    assert _count_attempts(db_path) == 0


def test_ac6_foreign_topic_question_only_rejected(client, db_path):
    r = client.post("/test/1", data={"q_4": "0"}, follow_redirects=False)
    assert r.status_code == 400
    assert "Ответь хотя бы на один вопрос" in r.text
    assert _count_attempts(db_path) == 0


def test_ac6_invalid_value_ignored_valid_kept(client, db_path):
    r = client.post("/test/1", data={"q_1": "x", "q_2": "1"}, follow_redirects=False)
    assert r.status_code == 303
    assert _count_attempts(db_path) == 1


def test_ac6_partial_submit_unanswered_subtopic_dashed(client):
    r = client.post("/test/1", data={"q_1": "0"}, follow_redirects=False)
    assert r.status_code == 303
    page = client.get("/results/1").text
    assert _score_after(page, "№1. Предел последовательности") == "100%"
    assert _score_after(page, "№2. Замечательные пределы") == "—"
    assert _weak_numbers(page, "Что повторять в теме") == []
    assert ALL_REPEATED in page


def test_ac7_unknown_objects_return_html_404(client):
    for r in (
        client.get("/tickets/999"),
        client.get("/test/99"),
        client.get("/results/99"),
        client.post("/cards/999", data={"known": "1"}),
    ):
        assert r.status_code == 404
        assert r.headers["content-type"].startswith("text/html")


def test_ac7_post_unknown_topic_404_extra(client):
    assert client.post("/test/99", data={"q_1": "0"}).status_code == 404


@pytest.mark.parametrize("data", [{"known": "5"}, {}])
def test_ac7_bad_known_returns_400(client, data):
    assert client.post("/cards/1", data=data).status_code == 400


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


def test_ac9_previous_attempt_shown(client, submit_s1):
    submit_s1(client)
    assert submit_s1(client, S1_FIXED).status_code == 303
    page = client.get("/results/1").text
    assert _score_vals(page)[0] == "100%"
    assert "Прошлая проверка: 67%" in page


def test_ac9_first_attempt_has_no_previous_line_extra(client, submit_s1):
    submit_s1(client)
    assert "Прошлая проверка: 67%" not in client.get("/results/1").text


def test_ac10_mistakes_block_only_on_wrong_subtopic(client, submit_s1):
    submit_s1(client)
    page = client.get("/tickets/1").text
    assert "Ошибки в последней проверке" in page
    assert "frac{n+1}{n}" in page
    assert "Ошибки в последней проверке" not in client.get("/tickets/2").text
    assert "Ошибки в последней проверке" not in client.get("/tickets/3").text


def test_ac10_no_mistakes_block_before_any_attempt_extra(client):
    assert "Ошибки в последней проверке" not in client.get("/tickets/1").text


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
    assert _weak_numbers(client.get("/results/1").text, "Что повторять в теме") == []

    submit_s1(other)
    assert _weak_numbers(other.get("/results/1").text, "Что повторять в теме") == [1]


def test_ac12_foreign_origin_rejected(client):
    r = client.post("/reset", headers={"Origin": "http://evil.example"}, follow_redirects=False)
    assert r.status_code == 403


def test_ac12_no_origin_and_same_origin_pass(client):
    assert client.post("/reset", follow_redirects=False).status_code == 303
    r = client.post("/reset", headers={"Origin": "http://testserver"}, follow_redirects=False)
    assert r.status_code == 303


def test_index_lists_subtopics_under_topics_extra(client, sample_data):
    html = client.get("/").text
    limits, derivative = html.index("Пределы"), html.index("Производная")
    for t in sample_data["tickets"]:
        assert 'href="/tickets/%d"' % t["number"] in html
    assert limits < html.index('href="/tickets/1"') < html.index('href="/tickets/2"') < derivative
    assert html.index('href="/tickets/3"') > derivative


def test_test_page_groups_questions_by_subtopic_extra(client):
    r = client.get("/test/1")
    assert r.status_code == 200
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", r.text, re.S)
    assert h1 and "Проверка: Пределы" in h1.group(1)
    assert _h2(r.text) == ["№1. Предел последовательности", "№2. Замечательные пределы"]
    assert re.findall(r'name="q_(\d+)"', r.text) == ["1"] * 3 + ["2"] * 3 + ["3"] * 3
    assert "q_4" not in r.text


def test_ticket_page_heading_and_topic_link_extra(client):
    html = client.get("/tickets/1").text
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    assert h1 and "№1. Предел последовательности" in h1.group(1)
    assert "Тема:" in html and 'href="/results/1"' in html


ANSWER_TEX = (
    "Аксиомы сложения: $a+b=b+a$\n\n"
    "Теорема о пределе: единственность $\\lim x_n$\n"
    "Просто строка без двоеточия\n"
    "Формула $f: X\\to Y$ внутри\n\n"
    "Тест: <b>x</b>"
)


def _answer_page(tmp_path, sample_data):
    data = copy.deepcopy(sample_data)
    data["tickets"][0]["answer_tex"] = ANSWER_TEX
    from seed import load
    path = tmp_path / "answer.db"
    load(data, str(path))
    return TestClient(create_app(str(path))).get("/tickets/1").text


def test_answer_italic_lead_blocks_and_escaping_5a(tmp_path, sample_data):
    # EXTRA (spec 5a): answer_blocks parsing, italic lead, block split, escaping
    html = _answer_page(tmp_path, sample_data)
    assert "<em>Аксиомы сложения:</em>" in html
    assert "<em>Теорема о пределе:</em>" in html
    assert "<em>Просто строка" not in html
    assert "<em>Формула" not in html
    assert "Просто строка без двоеточия" in html
    assert "Формула $f: X" in html

    blocks = [m.start() for m in re.finditer(r'class="[^"]*\banswer-block\b', html)]
    assert len(blocks) == 3
    assert blocks[0] < html.index("<em>Аксиомы сложения:</em>") < blocks[1]
    assert blocks[1] < html.index("<em>Теорема о пределе:</em>") < blocks[2]
    assert blocks[1] < html.index("Формула $f") < blocks[2]
    assert len(re.findall(r'class="[^"]*\banswer-line\b', html)) == 5

    assert "<b>x</b>" not in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html
