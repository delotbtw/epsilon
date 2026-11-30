import argparse
import json
import os
import sys

from app.db import connect, init_db


def _blank(value):
    return not isinstance(value, str) or not value.strip()


def validate(data):
    errors = []
    if not isinstance(data, dict):
        return ["Корень файла должен быть объектом"]
    sections = data.get("sections") or []
    tickets = data.get("tickets") or []
    section_ids = set()
    for s in sections:
        sid = s.get("id")
        if sid in section_ids:
            errors.append(f"Раздел: повторяющийся id {sid}")
        section_ids.add(sid)
        if _blank(s.get("title")):
            errors.append(f"Раздел {sid}: пустой title")
    numbers = set()
    total_questions = 0
    for t in tickets:
        num = t.get("number")
        label = f"Билет {num}"
        if num in numbers:
            errors.append(f"{label}: повторяющийся number")
        numbers.add(num)
        if t.get("section_id") not in section_ids:
            errors.append(f"{label}: неизвестный section_id {t.get('section_id')}")
        for field in ("title", "answer_tex"):
            if _blank(t.get(field)):
                errors.append(f"{label}: пустое поле {field}")
        if "short_title" in t and (
            _blank(t["short_title"]) or len(t["short_title"]) > 60
        ):
            errors.append(f"{label}: некорректное поле short_title")
        cards = t.get("cards") or []
        if not cards:
            errors.append(f"{label}: нет карточек")
        for i, c in enumerate(cards, 1):
            for field in ("front_tex", "back_tex"):
                if _blank(c.get(field)):
                    errors.append(f"{label}, карточка {i}: пустое поле {field}")
        for i, q in enumerate(t.get("questions") or [], 1):
            total_questions += 1
            qlabel = f"{label}, вопрос {i}"
            if _blank(q.get("text_tex")):
                errors.append(f"{qlabel}: пустое поле text_tex")
            options = q.get("options")
            if not isinstance(options, list) or not 2 <= len(options) <= 5:
                errors.append(f"{qlabel}: вариантов должно быть от 2 до 5")
                continue
            if any(_blank(o) for o in options):
                errors.append(f"{qlabel}: пустой вариант ответа")
            ci = q.get("correct_index")
            if not isinstance(ci, int) or isinstance(ci, bool) or not 0 <= ci < len(options):
                errors.append(f"{qlabel}: некорректный correct_index {ci}")
            if "explanation_tex" in q and _blank(q["explanation_tex"]):
                errors.append(f"{qlabel}: пустое поле explanation_tex")
    if total_questions < 1:
        errors.append("В файле нет ни одного вопроса")
    return errors


def load(data, db_path):
    if os.path.exists(db_path):
        os.remove(db_path)
    init_db(db_path)
    conn = connect(db_path)
    counts = {"sections": 0, "tickets": 0, "questions": 0, "cards": 0}
    try:
        for s in data["sections"]:
            conn.execute(
                "INSERT INTO sections (id, title, position) VALUES (?, ?, ?)",
                (s["id"], s["title"], s["position"]),
            )
            counts["sections"] += 1
        question_id = card_id = 0
        for ticket_id, t in enumerate(data["tickets"], 1):
            conn.execute(
                "INSERT INTO tickets (id, number, title, section_id, answer_tex, short_title) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (ticket_id, t["number"], t["title"], t["section_id"], t["answer_tex"],
                 t.get("short_title")),
            )
            counts["tickets"] += 1
            for q in t.get("questions", []):
                question_id += 1
                conn.execute(
                    "INSERT INTO questions (id, ticket_id, text_tex, options_json, correct_index, "
                    "explanation_tex) VALUES (?, ?, ?, ?, ?, ?)",
                    (question_id, ticket_id, q["text_tex"],
                     json.dumps(q["options"], ensure_ascii=False), q["correct_index"],
                     q.get("explanation_tex")),
                )
                counts["questions"] += 1
            for c in t.get("cards", []):
                card_id += 1
                conn.execute(
                    "INSERT INTO cards (id, ticket_id, front_tex, back_tex) VALUES (?, ?, ?, ?)",
                    (card_id, ticket_id, c["front_tex"], c["back_tex"]),
                )
                counts["cards"] += 1
        conn.commit()
    finally:
        conn.close()
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/matan.json")
    parser.add_argument("--db", default="app.db")
    parser.add_argument("--check", metavar="FILE")
    args = parser.parse_args(argv)

    path = args.check or args.data
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    errors = validate(data)
    if errors:
        print("\n".join(errors))
        return 1
    if args.check:
        print("OK")
        return 0
    c = load(data, args.db)
    print(f"Загружено: {c['sections']} разделов, {c['tickets']} билетов, "
          f"{c['questions']} вопросов, {c['cards']} карточек")
    return 0


if __name__ == "__main__":
    sys.exit(main())
