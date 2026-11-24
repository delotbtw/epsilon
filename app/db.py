import sqlite3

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


def list_sections_with_counts(db_path):
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT s.id, s.title, COUNT(t.id) AS tickets_count "
            "FROM sections s LEFT JOIN tickets t ON t.section_id = s.id "
            "GROUP BY s.id ORDER BY s.position, s.id"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
