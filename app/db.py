import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from app.results import mistakes_for_ticket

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
    correct_index INTEGER NOT NULL,
    explanation_tex TEXT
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
    section_id INTEGER REFERENCES sections(id),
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
        columns = [r["name"] for r in conn.execute("PRAGMA table_info(attempts)")]
        if "section_id" not in columns:
            conn.execute("ALTER TABLE attempts ADD COLUMN section_id INTEGER")
        q_columns = [r["name"] for r in conn.execute("PRAGMA table_info(questions)")]
        if "explanation_tex" not in q_columns:
            conn.execute("ALTER TABLE questions ADD COLUMN explanation_tex TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_attempts_sid_section ON attempts(sid, section_id, id)"
        )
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


def get_section(conn, section_id):
    row = conn.execute(
        "SELECT id, title FROM sections WHERE id = ?", (section_id,)
    ).fetchone()
    return dict(row) if row else None


def list_questions_by_ticket(conn, section_id):
    rows = conn.execute(
        "SELECT t.number, t.title AS ticket_title, q.id, q.text_tex, q.options_json "
        "FROM questions q JOIN tickets t ON t.id = q.ticket_id "
        "WHERE t.section_id = ? ORDER BY t.number, q.id",
        (section_id,),
    ).fetchall()
    groups = []
    for r in rows:
        if not groups or groups[-1]["number"] != r["number"]:
            groups.append(
                {"number": r["number"], "title": r["ticket_title"], "questions": []}
            )
        groups[-1]["questions"].append(
            {"id": r["id"], "text_tex": r["text_tex"], "options": json.loads(r["options_json"])}
        )
    return groups


def parse_answers(conn, section_id, form):
    answers = {}
    rows = conn.execute(
        "SELECT q.id, q.options_json FROM questions q JOIN tickets t ON t.id = q.ticket_id "
        "WHERE t.section_id = ?",
        (section_id,),
    ).fetchall()
    for r in rows:
        raw = form.get("q_%d" % r["id"])
        if raw is None:
            continue
        try:
            idx = int(raw)
        except (TypeError, ValueError):
            continue
        if 0 <= idx < len(json.loads(r["options_json"])):
            answers[r["id"]] = idx
    return answers


def save_attempt(conn, sid, section_id, answers):
    correct = {
        r["id"]: r["correct_index"]
        for r in conn.execute("SELECT id, correct_index FROM questions").fetchall()
    }
    try:
        cur = conn.execute(
            "INSERT INTO attempts (sid, section_id, created_at) VALUES (?, ?, ?)",
            (sid, section_id, _now()),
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
        conn.execute(
            "DELETE FROM card_marks WHERE sid = ? AND card_id IN "
            "(SELECT c.id FROM cards c JOIN tickets t ON t.id = c.ticket_id "
            " WHERE t.section_id = ?)",
            (sid, section_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return attempt_id


LEAD_KINDS = {
    "Определение": "def",
    "Определения": "def",
    "Доказательство": "proof",
    "Замечание": "note",
    "Пример": "note",
    "Теорема": "thm",
    "Лемма": "thm",
    "Следствие": "thm",
    "Свойство": "thm",
    "Свойства": "thm",
    "Критерий": "thm",
    "Утверждение": "thm",
    "Аксиома": "thm",
    "Аксиомы": "thm",
    "Принцип": "thm",
}
LEAD_MAX_LEN = 90


def _keyword_lead(line):
    first = line.split(None, 1)[0].rstrip(".:,;")
    kind = LEAD_KINDS.get(first)
    if kind is None:
        return None
    ends = [i for i in (line.find(". "), line.find(": ")) if i >= 0]
    if ends:
        cut = min(ends) + 1
    elif line[-1] in ".:":
        cut = len(line)
    else:
        return None
    lead = line[:cut]
    if "$" in lead or len(lead) > LEAD_MAX_LEN:
        return None
    return {"lead": lead, "kind": kind, "text": line[cut:].strip()}


def _split_line(line):
    keyword = _keyword_lead(line)
    if keyword is not None:
        return keyword
    head, sep, rest = line.partition(": ")
    if sep and 0 < len(head) <= 60 and "$" not in head and ":" not in head:
        return {"lead": head + ":", "kind": "", "text": rest.strip()}
    return {"lead": "", "kind": "", "text": line}


def split_answer(text):
    blocks = []
    for raw_block in (text or "").split("\n\n"):
        lines = []
        for raw in raw_block.split("\n"):
            line = raw.strip()
            if line:
                lines.append(_split_line(line))
        if lines:
            blocks.append(lines)
    return blocks


def get_ticket(conn, number, sid):
    t = conn.execute(
        "SELECT t.id, t.number, t.title, t.answer_tex, t.section_id, "
        "s.title AS section_title "
        "FROM tickets t JOIN sections s ON s.id = t.section_id WHERE t.number = ?",
        (number,),
    ).fetchone()
    if t is None:
        return None
    ticket = dict(t)
    ticket["answer_blocks"] = split_answer(ticket["answer_tex"])
    prev_row = conn.execute(
        "SELECT MAX(number) AS n FROM tickets WHERE number < ?", (number,)
    ).fetchone()
    next_row = conn.execute(
        "SELECT MIN(number) AS n FROM tickets WHERE number > ?", (number,)
    ).fetchone()
    ticket["prev_number"] = prev_row["n"]
    ticket["next_number"] = next_row["n"]
    cards = conn.execute(
        "SELECT c.id, c.front_tex, c.back_tex, m.known FROM cards c "
        "LEFT JOIN card_marks m ON m.card_id = c.id AND m.sid = ? "
        "WHERE c.ticket_id = ? ORDER BY c.id",
        (sid, ticket["id"]),
    ).fetchall()
    ticket["cards"] = [dict(c) for c in cards]
    ticket["mistakes"] = mistakes_for_ticket(conn, sid, ticket["id"], ticket["section_id"])
    return ticket


def set_card_mark(conn, sid, card_id, known):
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
