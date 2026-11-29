import re

from app.db import split_answer
from tests.conftest import S1_FIXED

FIRST_ROW_KEYS = {"lead", "kind", "text"}
ANSWER = (
    "Теорема (Вейерштрасса). Всякая $f$ ...\n"
    "Доказательство.\n"
    "Определение: число $A$ ...\n"
    "Связь: текст\n"
    "Просто $x$ строка"
)


def element(html, pattern):
    m = re.search(pattern, html, re.S)
    assert m, "element not found: " + pattern
    return m.group(0)


def text_of(fragment):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


def test_ac19_split_answer_lead_and_kind():
    blocks = split_answer(ANSWER)
    rows = [row for block in blocks for row in block]
    assert len(rows) == 5
    assert all(set(row) == FIRST_ROW_KEYS for row in rows)
    got = [(row["lead"], row["kind"]) for row in rows]
    assert got == [
        ("Теорема (Вейерштрасса).", "thm"),
        ("Доказательство.", "proof"),
        ("Определение:", "def"),
        ("Связь:", ""),
        ("", ""),
    ]
    assert rows[1]["text"] == ""
    assert rows[3]["text"] == "текст"
    assert rows[4]["text"] == "Просто $x$ строка"


def test_ac20_theorem_block_has_kind_class_and_strong_lead(client):
    page = client.get("/tickets/1").text
    answer = element(page, r'<[^>]*class="[^"]*\banswer\b[^"]*"[^>]*>.*')
    assert re.search(r'<div class="[^"]*\banswer-block\b[^"]*\bkind-thm\b[^"]*"', answer) or re.search(
        r'<div class="[^"]*\bkind-thm\b[^"]*\banswer-block\b[^"]*"', answer
    )
    assert '<strong class="lead">Теорема.</strong>' in answer


def test_ac21_summary_absent_without_attempts(client):
    assert not re.search(r'<p[^>]*class="[^"]*\bsummary\b', client.get("/").text)


def test_ac21_summary_after_first_check(client, submit_s1):
    submit_s1(client)
    page = client.get("/").text
    summary = element(page, r'<p[^>]*class="[^"]*\bsummary\b[^"]*"[^>]*>.*?</p>')
    assert "Проверено 1 из 2 тем" in text_of(summary)
    assert "Слабых подтем: 1" in text_of(summary)
    assert re.search(r'<a[^>]*href="/results"', summary)


def nav_of(client, number):
    page = client.get(f"/tickets/{number}").text
    return element(page, r'<nav[^>]*class="[^"]*\bticket-nav\b[^"]*"[^>]*>.*?</nav>')


def test_ac22_first_ticket_has_only_next_link(client):
    nav = nav_of(client, 1)
    assert 'href="/tickets/2"' in nav
    assert "←" not in nav


def test_ac22_last_ticket_has_only_prev_link(client):
    nav = nav_of(client, 3)
    assert 'href="/tickets/2"' in nav
    assert "→" not in nav


def test_ac22_middle_ticket_has_both_links(client):
    nav = nav_of(client, 2)
    assert 'href="/tickets/1"' in nav
    assert 'href="/tickets/3"' in nav
    assert "←" in nav
    assert "→" in nav


def test_ac22_cards_progress_counts_known(client):
    page = client.get("/tickets/1").text
    progress = element(page, r'<span[^>]*class="[^"]*\bcards-progress\b[^"]*"[^>]*>.*?</span>')
    assert text_of(progress) == "Знаю 0 из 2"
    client.post("/cards/1", data={"known": "1"})
    page = client.get("/tickets/1").text
    progress = element(page, r'<span[^>]*class="[^"]*\bcards-progress\b[^"]*"[^>]*>.*?</span>')
    assert text_of(progress) == "Знаю 1 из 2"


def test_ac23_no_history_after_single_attempt(client, submit_s1):
    submit_s1(client)
    page = client.get("/results/1").text
    assert not re.search(r'<section[^>]*class="[^"]*\bhistory\b', page)


def test_ac23_history_svg_lists_percents_oldest_first(client, submit_s1):
    submit_s1(client)
    submit_s1(client, S1_FIXED)
    submit_s1(client, {"q_1": "0", "q_2": "0", "q_3": "0"})
    page = client.get("/results/1").text
    section = element(page, r'<section[^>]*class="[^"]*\bhistory\b[^"]*"[^>]*>.*?</section>')
    svg = element(section, r"<svg[^>]*>")
    assert 'role="img"' in svg
    label = re.search(r'aria-label="([^"]*)"', svg)
    assert label and "67%, 100%, 33%" in label.group(1)


def test_ac24_favicon_served_and_linked(client):
    r = client.get("/static/favicon.svg")
    assert r.status_code == 200
    assert "<svg" in r.text
    assert re.search(r'<link[^>]*rel="icon"', client.get("/").text)


def test_ac24_print_stylesheet_served_and_linked_with_print_media(client):
    assert client.get("/static/print.css").status_code == 200
    link = element(client.get("/").text, r'<link[^>]*print\.css[^>]*>')
    assert 'media="print"' in link


def test_ac25_how_steps_only_before_first_check(client, submit_s1):
    steps = element(client.get("/").text, r'<ol[^>]*class="[^"]*\bhow-steps\b[^"]*"[^>]*>.*?</ol>')
    assert len(re.findall(r"<li\b", steps)) == 3
    submit_s1(client, S1_FIXED)
    assert not re.search(r'class="[^"]*\bhow-steps\b', client.get("/").text)
