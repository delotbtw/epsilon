import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY,
    number INTEGER UNIQUE NOT NULL,
    title TEXT NOT NULL,
    section_id INTEGER NOT NULL REFERENCES sections(id),
    answer_tex TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    text_tex TEXT NOT NULL,
    options_json TEXT NOT NULL,
    correct_index INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    front_tex TEXT NOT NULL,
    back_tex TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY,
    sid TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS answers (
    attempt_id INTEGER NOT NULL REFERENCES attempts(id),
    question_id INTEGER NOT NULL,
    chosen_index INTEGER NOT NULL,
    is_correct INTEGER NOT NULL,
    PRIMARY KEY (attempt_id, question_id)
);
CREATE TABLE IF NOT EXISTS card_marks (
    sid TEXT NOT NULL,
    card_id INTEGER NOT NULL,
    known INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (sid, card_id)
);
"""


def connect(db_path):
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path):
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def list_sections_with_counts(conn):
    rows = conn.execute(
        "SELECT s.id, s.title, COUNT(t.id) AS tickets_count "
        "FROM sections s LEFT JOIN tickets t ON t.section_id = s.id "
        "GROUP BY s.id ORDER BY s.position, s.id"
    ).fetchall()
    sections = [dict(r) for r in rows]
    by_id = {}
    for section in sections:
        section["tickets"] = []
        by_id[section["id"]] = section["tickets"]
    tickets = conn.execute(
        "SELECT section_id, number, title FROM tickets ORDER BY number"
    ).fetchall()
    for t in tickets:
        if t["section_id"] in by_id:
            by_id[t["section_id"]].append({"number": t["number"], "title": t["title"]})
    return sections


@contextmanager
def session(db_path):
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def _now():
    return datetime.now(timezone.utc).isoformat()


def list_questions_by_section(conn):
    rows = conn.execute(
        "SELECT s.id AS section_id, s.title AS section_title, q.id, q.text_tex, q.options_json "
        "FROM questions q JOIN tickets t ON t.id = q.ticket_id "
        "JOIN sections s ON s.id = t.section_id "
        "ORDER BY s.position, s.id, t.number, q.id"
    ).fetchall()
    groups = []
    for r in rows:
        if not groups or groups[-1]["id"] != r["section_id"]:
            groups.append({"id": r["section_id"], "title": r["section_title"], "questions": []})
        groups[-1]["questions"].append(
            {"id": r["id"], "text_tex": r["text_tex"], "options": json.loads(r["options_json"])}
        )
    return groups


def parse_answers(conn, form):
    """Return (answers {question_id: index}, all_values_valid); missing answers are skipped."""
    answers = {}
    complete = True
    for r in conn.execute("SELECT id, options_json FROM questions").fetchall():
        raw = form.get("q_%d" % r["id"])
        if raw is None or raw == "":
            continue
        try:
            idx = int(raw)
        except (TypeError, ValueError):
            complete = False
            continue
        if 0 <= idx < len(json.loads(r["options_json"])):
            answers[r["id"]] = idx
        else:
            complete = False
    return answers, complete


def save_attempt(conn, sid, answers):
    correct = {
        r["id"]: r["correct_index"]
        for r in conn.execute("SELECT id, correct_index FROM questions").fetchall()
    }
    try:
        cur = conn.execute(
            "INSERT INTO attempts (sid, created_at) VALUES (?, ?)", (sid, _now())
        )
        attempt_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO answers (attempt_id, question_id, chosen_index, is_correct) "
            "VALUES (?, ?, ?, ?)",
            [
                (attempt_id, qid, idx, int(correct.get(qid) == idx))
                for qid, idx in answers.items()
            ],
        )
        conn.execute("DELETE FROM card_marks WHERE sid = ?", (sid,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return attempt_id


def latest_attempt(conn, sid):
    row = conn.execute(
        "SELECT id, created_at FROM attempts WHERE sid = ? ORDER BY id DESC LIMIT 1", (sid,)
    ).fetchone()
    return dict(row) if row else None


def section_scores(conn, attempt_id):
    rows = conn.execute(
        "SELECT s.id, s.title, COUNT(a.question_id) AS total, "
        "COALESCE(SUM(a.is_correct), 0) AS correct "
        "FROM sections s "
        "LEFT JOIN tickets t ON t.section_id = s.id "
        "LEFT JOIN questions q ON q.ticket_id = t.id "
        "LEFT JOIN answers a ON a.question_id = q.id AND a.attempt_id = ? "
        "GROUP BY s.id ORDER BY s.position, s.id",
        (attempt_id,),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "percent": round(100 * r["correct"] / r["total"]) if r["total"] else None,
        }
        for r in rows
    ]


def weak_tickets(conn, sid, attempt_id):
    rows = conn.execute(
        "SELECT t.number, t.title FROM tickets t JOIN sections s ON s.id = t.section_id "
        "WHERE EXISTS (SELECT 1 FROM answers a JOIN questions q ON q.id = a.question_id "
        "              WHERE a.attempt_id = ? AND q.ticket_id = t.id AND a.is_correct = 0) "
        "AND EXISTS (SELECT 1 FROM cards c WHERE c.ticket_id = t.id AND NOT EXISTS "
        "            (SELECT 1 FROM card_marks m "
        "             WHERE m.sid = ? AND m.card_id = c.id AND m.known = 1)) "
        "ORDER BY s.position, t.number",
        (attempt_id, sid),
    ).fetchall()
    return [dict(r) for r in rows]


def split_answer(text):
    blocks = []
    for raw_block in (text or "").split("\n\n"):
        lines = []
        for raw in raw_block.split("\n"):
            line = raw.strip()
            if not line:
                continue
            head, sep, rest = line.partition(": ")
            if sep and 0 < len(head) <= 60 and "$" not in head and ":" not in head:
                lines.append({"lead": head + ":", "text": rest.strip()})
            else:
                lines.append({"lead": "", "text": line})
        if lines:
            blocks.append(lines)
    return blocks


def get_ticket(conn, number, sid):
    t = conn.execute(
        "SELECT t.id, t.number, t.title, t.answer_tex, s.title AS section_title "
        "FROM tickets t JOIN sections s ON s.id = t.section_id WHERE t.number = ?",
        (number,),
    ).fetchone()
    if t is None:
        return None
    ticket = dict(t)
    ticket["answer_blocks"] = split_answer(ticket["answer_tex"])
    cards = conn.execute(
        "SELECT c.id, c.front_tex, c.back_tex, m.known FROM cards c "
        "LEFT JOIN card_marks m ON m.card_id = c.id AND m.sid = ? "
        "WHERE c.ticket_id = ? ORDER BY c.id",
        (sid, ticket["id"]),
    ).fetchall()
    ticket["cards"] = [dict(c) for c in cards]
    return ticket


def set_card_mark(conn, sid, card_id, known):
    """Upsert a mark; return ticket number of the card, or None if card is unknown."""
    row = conn.execute(
        "SELECT t.number FROM cards c JOIN tickets t ON t.id = c.ticket_id WHERE c.id = ?",
        (card_id,),
    ).fetchone()
    if row is None:
        return None
    conn.execute(
        "INSERT INTO card_marks (sid, card_id, known, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(sid, card_id) DO UPDATE SET known = excluded.known, "
        "updated_at = excluded.updated_at",
        (sid, card_id, known, _now()),
    )
    conn.commit()
    return row["number"]
