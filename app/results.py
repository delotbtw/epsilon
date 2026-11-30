import json

LAST_ATTEMPT_OF_SECTION = "(SELECT MAX(id) FROM attempts WHERE sid = ? AND section_id = s.id)"
LAST_ATTEMPT_OF_TICKET_SECTION = (
    "(SELECT MAX(id) FROM attempts WHERE sid = ? AND section_id = t.section_id)"
)
LAST_ATTEMPT_OF_PARAM = "(SELECT MAX(id) FROM attempts WHERE sid = ? AND section_id = ?)"


def _percent(correct, total):
    return round(100 * correct / total) if total else None


def topic_statuses(conn, sid):
    rows = conn.execute(
        "SELECT s.id, s.title, at.id AS attempt_id, COUNT(a.question_id) AS total, "
        "COALESCE(SUM(a.is_correct), 0) AS correct "
        "FROM sections s "
        "LEFT JOIN attempts at ON at.id = " + LAST_ATTEMPT_OF_SECTION + " "
        "LEFT JOIN answers a ON a.attempt_id = at.id "
        "GROUP BY s.id ORDER BY s.position, s.id",
        (sid,),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "percent": _percent(r["correct"], r["total"]),
            "checked": r["attempt_id"] is not None,
        }
        for r in rows
    ]


def has_attempts(conn, sid):
    row = conn.execute(
        "SELECT 1 FROM attempts WHERE sid = ? AND section_id IS NOT NULL LIMIT 1", (sid,)
    ).fetchone()
    return row is not None


def section_attempt_ids(conn, sid, section_id, limit=2):
    rows = conn.execute(
        "SELECT id FROM attempts WHERE sid = ? AND section_id = ? ORDER BY id DESC LIMIT ?",
        (sid, section_id, limit),
    ).fetchall()
    return [r["id"] for r in rows]


def attempt_percent(conn, attempt_id):
    row = conn.execute(
        "SELECT COUNT(*) AS total, COALESCE(SUM(is_correct), 0) AS correct "
        "FROM answers WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchone()
    return _percent(row["correct"], row["total"])


def section_history(conn, sid, section_id, limit=10):
    percents = []
    for attempt_id in section_attempt_ids(conn, sid, section_id, limit * 3):
        percent = attempt_percent(conn, attempt_id)
        if percent is not None:
            percents.append(percent)
        if len(percents) == limit:
            break
    percents.reverse()
    return percents


def subtopic_percents(conn, section_id, attempt_id):
    rows = conn.execute(
        "SELECT t.number, t.title, t.short_title, COUNT(a.question_id) AS total, "
        "COALESCE(SUM(a.is_correct), 0) AS correct "
        "FROM tickets t "
        "LEFT JOIN questions q ON q.ticket_id = t.id "
        "LEFT JOIN answers a ON a.question_id = q.id AND a.attempt_id = ? "
        "WHERE t.section_id = ? GROUP BY t.id ORDER BY t.number",
        (attempt_id, section_id),
    ).fetchall()
    return [
        {"number": r["number"], "title": r["title"], "short_title": r["short_title"],
         "percent": _percent(r["correct"], r["total"])}
        for r in rows
    ]


def weak_tickets(conn, sid, section_id=None):
    rows = conn.execute(
        "SELECT t.number, t.title, t.short_title, t.section_id, s.title AS section_title "
        "FROM tickets t JOIN sections s ON s.id = t.section_id "
        "WHERE EXISTS (SELECT 1 FROM answers a JOIN questions q ON q.id = a.question_id "
        "              WHERE a.attempt_id = " + LAST_ATTEMPT_OF_TICKET_SECTION + " "
        "              AND q.ticket_id = t.id AND a.is_correct = 0) "
        "AND EXISTS (SELECT 1 FROM cards c WHERE c.ticket_id = t.id AND NOT EXISTS "
        "            (SELECT 1 FROM card_marks m "
        "             WHERE m.sid = ? AND m.card_id = c.id AND m.known = 1)) "
        "ORDER BY s.position, t.number",
        (sid, sid),
    ).fetchall()
    return [
        {"number": r["number"], "title": r["title"], "short_title": r["short_title"],
         "section_title": r["section_title"]}
        for r in rows
        if section_id is None or r["section_id"] == section_id
    ]


def mistakes_for_ticket(conn, sid, ticket_id, section_id):
    rows = conn.execute(
        "SELECT q.text_tex, q.options_json, q.correct_index, q.explanation_tex, a.chosen_index "
        "FROM answers a JOIN questions q ON q.id = a.question_id "
        "WHERE a.attempt_id = " + LAST_ATTEMPT_OF_PARAM + " "
        "AND q.ticket_id = ? AND a.is_correct = 0 ORDER BY q.id",
        (sid, section_id, ticket_id),
    ).fetchall()
    result = []
    for r in rows:
        options = json.loads(r["options_json"])
        result.append(
            {
                "text_tex": r["text_tex"],
                "chosen_tex": options[r["chosen_index"]],
                "correct_tex": options[r["correct_index"]],
                "explanation_tex": r["explanation_tex"],
            }
        )
    return result
