import copy
import re

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from seed import load
from tests.helpers import badges, h2, weak_order


def test_ac7_post_unknown_topic_404_extra(client):
    assert client.post("/test/99", data={"q_1": "0"}).status_code == 404


def test_ac10_no_mistakes_block_before_any_attempt_extra(client):
    assert "Ошибки в последней проверке" not in client.get("/tickets/1").text


def swapped_db(tmp_path, sample_data):
    data = copy.deepcopy(sample_data)
    for s in data["sections"]:
        s["position"] = 3 - s["position"]
    path = tmp_path / "swapped.db"
    load(data, str(path))
    return str(path)


def test_weak_list_sorted_by_topic_position_then_number_extra(tmp_path, sample_data):
    client = TestClient(create_app(swapped_db(tmp_path, sample_data)))
    client.post("/test/1", data={"q_1": "1", "q_3": "0"})
    client.post("/test/2", data={"q_4": "1"})
    assert weak_order(client.get("/results").text) == [3, 1, 2]


def test_index_without_content_shows_seed_hint_extra(tmp_path):
    client = TestClient(create_app(str(tmp_path / "empty.db")))
    r = client.get("/")
    assert r.status_code == 200
    assert "Нет данных: запустите python seed.py" in r.text


def test_test_page_for_topic_without_questions_extra(tmp_path, sample_data):
    data = copy.deepcopy(sample_data)
    for t in data["tickets"]:
        if t["section_id"] == 2:
            t["questions"] = []
    path = tmp_path / "noq.db"
    load(data, str(path))
    r = TestClient(create_app(str(path))).get("/test/2")
    assert r.status_code == 200
    assert "В этой теме пока нет вопросов" in r.text


def test_card_badges_follow_marks_extra(client):
    assert badges(client.get("/tickets/1").text) == [
        ("none", "Не отмечено"),
        ("none", "Не отмечено"),
    ]
    client.post("/cards/1", data={"known": "1"})
    client.post("/cards/2", data={"known": "0"})
    assert badges(client.get("/tickets/1").text) == [
        ("known", "Знаю"),
        ("unknown", "Не знаю"),
    ]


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
    assert h2(r.text) == ["№1. Предел последовательности", "№2. Замечательные пределы"]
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


def answer_page(tmp_path, sample_data):
    data = copy.deepcopy(sample_data)
    data["tickets"][0]["answer_tex"] = ANSWER_TEX
    path = tmp_path / "answer.db"
    load(data, str(path))
    return TestClient(create_app(str(path))).get("/tickets/1").text


def test_answer_lead_blocks_and_escaping_5a_11_1(tmp_path, sample_data):
    html = answer_page(tmp_path, sample_data)
    assert '<strong class="lead">Аксиомы сложения:</strong>' in html
    assert '<strong class="lead">Теорема о пределе:</strong>' in html
    assert "<em>Просто строка" not in html
    assert "<em>Формула" not in html
    assert "Просто строка без двоеточия" in html
    assert "Формула $f: X" in html

    blocks = [m.start() for m in re.finditer(r'class="[^"]*\banswer-block\b', html)]
    assert len(blocks) == 3
    assert blocks[0] < html.index('<strong class="lead">Аксиомы сложения:</strong>') < blocks[1]
    assert blocks[1] < html.index('<strong class="lead">Теорема о пределе:</strong>') < blocks[2]
    assert blocks[1] < html.index("Формула $f") < blocks[2]
    assert len(re.findall(r'class="[^"]*\banswer-line\b', html)) == 5

    assert "<b>x</b>" not in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html
