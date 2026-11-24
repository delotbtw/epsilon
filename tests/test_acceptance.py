import copy
import json
import re
import sqlite3
import subprocess
import sys

from fastapi.testclient import TestClient

from app.main import create_app
from seed import validate
from tests.conftest import ROOT, SCENARIO_S


def _repeat_section(html):
    return html[html.index("Что повторять"):]


def _count_attempts(db_path):
    con = sqlite3.connect(db_path)
    try:
        return con.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    finally:
        con.close()


def test_ac1_index_shows_sections(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Пределы" in r.text
    assert "Производная" in r.text


def test_index_lists_tickets_under_sections_without_diagnostic(client, sample_data):
    # USER decision: index expands each section into its ticket list (EXTRA, not in spec AC)
    r = client.get("/")
    assert r.status_code == 200
    html = r.text
    for t in sample_data["tickets"]:
        assert f'href="/tickets/{t["number"]}"' in html
        assert t["title"] in html

    limits = html.index("Пределы")
    derivative = html.index("Производная")
    assert limits < derivative
    for number in (1, 2):
        link = html.index('href="/tickets/%d"' % number)
        assert limits < link < derivative
    assert html.index('href="/tickets/3"') > derivative

    assert client.get("/tickets/1").status_code == 200


def test_ac2_results_percent_and_weak_list(client, submit_scenario):
    resp = submit_scenario(client)
    assert resp.status_code == 303
    r = client.get("/results")
    assert r.status_code == 200
    assert "67%" in r.text
    assert "100%" in r.text
    weak = _repeat_section(r.text)
    assert "Предел последовательности" in weak
    assert "Замечательные пределы" not in weak
    assert "Теорема Ролля" not in weak
    assert "/tickets/1" in weak
    assert "/tickets/2" not in weak
    assert "/tickets/3" not in weak


def test_ac3_data_survives_app_restart(db_path, submit_scenario):
    first = TestClient(create_app(db_path))
    submit_scenario(first)
    before = first.get("/results").text
    sid = first.cookies.get("sid")
    assert sid

    second = TestClient(create_app(db_path))
    second.cookies.set("sid", sid)
    after = second.get("/results")
    assert after.status_code == 200
    assert "Сначала пройди диагностику" not in after.text
    assert "67%" in after.text
    weak = _repeat_section(after.text)
    assert "/tickets/1" in weak
    assert "/tickets/2" not in weak
    assert "/tickets/3" not in weak
    assert "Предел последовательности" in _repeat_section(before)


def test_ac4_other_client_and_reset_see_no_data(client, db_path, submit_scenario):
    submit_scenario(client)
    assert "67%" in client.get("/results").text

    stranger = TestClient(create_app(db_path))
    assert "Сначала пройди диагностику" in stranger.get("/results").text

    old_sid = client.cookies.get("sid")
    r = client.post("/reset", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/"
    assert client.cookies.get("sid") != old_sid
    assert "Сначала пройди диагностику" in client.get("/results").text


def test_ac5_card_marks_change_weak_list_and_diagnostic_resets(client, submit_scenario):
    submit_scenario(client)

    r = client.post("/cards/1", data={"known": "1"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/tickets/1"
    assert "/tickets/1" in _repeat_section(client.get("/results").text)

    client.post("/cards/2", data={"known": "1"}, follow_redirects=False)
    results = client.get("/results").text
    assert "/tickets/1" not in _repeat_section(results)
    assert "Все слабые вопросы повторены" in results

    client.post("/cards/2", data={"known": "0"}, follow_redirects=False)
    assert "/tickets/1" in _repeat_section(client.get("/results").text)

    client.post("/cards/2", data={"known": "1"}, follow_redirects=False)
    assert "/tickets/1" not in _repeat_section(client.get("/results").text)
    submit_scenario(client)
    assert "/tickets/1" in _repeat_section(client.get("/results").text)
    page = client.get("/tickets/1").text
    assert "Не отмечено" in page
    assert "Знаю" in page


def test_ac6_empty_submit_rejected_without_attempt(client, db_path):
    before = _count_attempts(db_path)
    r = client.post("/test", data={}, follow_redirects=False)
    assert r.status_code == 400
    assert "Ответь хотя бы на один вопрос" in r.text
    assert _count_attempts(db_path) == before


def test_ac6_partial_submit_accepted_and_unanswered_section_dashed(client, db_path):
    before = _count_attempts(db_path)
    r = client.post("/test", data={"q_2": "0"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/results"
    assert _count_attempts(db_path) == before + 1

    page = client.get("/results")
    assert page.status_code == 200
    assert "Сначала пройди диагностику" not in page.text
    assert "0%" in page.text
    assert "—" in page.text.split("Что повторять")[0]
    weak = _repeat_section(page.text)
    assert "/tickets/1" in weak
    assert "/tickets/2" not in weak
    assert "/tickets/3" not in weak


def test_ac7_unknown_ticket_card_and_bad_known(client):
    assert client.get("/tickets/999").status_code == 404
    assert client.post("/cards/999", data={"known": "1"}).status_code == 404
    assert client.post("/cards/1", data={"known": "5"}).status_code == 400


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


def test_index_terminology_and_layout_5a(client):
    # EXTRA (spec 5a): terminology, removed tagline, buttons
    html = client.get("/").text
    assert "вопросов: " in html
    assert "билетов:" not in html
    assert "Узнай свои слабые билеты" not in html
    for label in ("Пройти диагностику", "Что повторять", "Начать заново"):
        assert label in html


def test_ticket_page_heading_and_title_5a(client):
    # EXTRA (spec 5a): "Вопрос N." heading, no "Раздел:", tab title
    html = client.get("/tickets/1").text
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    assert h1 and "Вопрос 1." in h1.group(1)
    assert "Раздел:" not in html
    title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S)
    assert title and "Вопрос 1 — Эпсилон" in title.group(1)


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
