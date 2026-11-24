import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

NO_ATTEMPTS = "Сначала проверь хотя бы одну тему"
NOT_CHECKED = "Тема ещё не проверена"
ALL_REPEATED = "Все слабые подтемы повторены"

SCORE_RE = r'class="[^"]*\bscore-val\b[^"]*"[^>]*>\s*(.*?)\s*<'


def score_vals(html):
    return [v.strip() for v in re.findall(SCORE_RE, html, re.S)]


def score_after(html, label):
    start = html.index(label)
    m = re.search(SCORE_RE, html[start:], re.S)
    assert m, "no score-val after " + label
    return m.group(1).strip()


def weak_numbers(html, heading="Что повторять"):
    section = html[html.rindex(heading):]
    return sorted({int(n) for n in re.findall(r'href="/tickets/(\d+)"', section)})


def weak_order(html, heading="Что повторять"):
    section = html[html.rindex(heading):]
    return [int(n) for n in re.findall(r'href="/tickets/(\d+)"', section)]


def h2(html):
    return [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<h2[^>]*>(.*?)</h2>", html, re.S)]


def badges(html):
    found = re.findall(r'<span class="badge badge-(\w+)">(.*?)</span>', html, re.S)
    return [(kind, text.strip()) for kind, text in found]


def count_attempts(db_path):
    con = sqlite3.connect(db_path)
    try:
        return con.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    finally:
        con.close()


def marks(db_path):
    con = sqlite3.connect(db_path)
    try:
        return dict(con.execute("SELECT card_id, known FROM card_marks").fetchall())
    finally:
        con.close()
