import copy
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from seed import validate
from tests.helpers import score_vals

EXPLANATION = r"Так как $\frac{n+1}{n} = 1 + n^{-1}$ и $n^{-1} \to 0$."
CORRECT_LABEL = "Верный ответ:"


def mistakes_block(page):
    m = re.search(r'<section class="mistakes">(.*?)</section>', page, re.S)
    assert m, "no mistakes block"
    return m.group(1)


def details_blocks(block):
    return re.findall(r"<details([^>]*)>(.*?)</details>", block, re.S)


def visible_text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def test_ac14_details_with_correct_answer_and_explanation(client, submit_s1):
    submit_s1(client)
    page = client.get("/tickets/1").text
    block = mistakes_block(page)
    details = details_blocks(block)
    assert len(details) == 1
    attrs, inner = details[0]
    assert not re.search(r"\bopen\b", attrs)
    summary = re.search(r"<summary[^>]*>(.*?)</summary>", inner, re.S)
    assert summary and visible_text(summary.group(1)) == "Разбор"
    assert CORRECT_LABEL in inner
    assert "$1$" in inner
    assert EXPLANATION in inner
    outside = block.replace(inner, "")
    assert CORRECT_LABEL not in outside
    assert EXPLANATION not in outside


def test_ac15_details_without_explanation_when_field_absent(client, submit_s1):
    assert client.post("/test/1", data={"q_1": "0", "q_2": "1", "q_3": "0"}, follow_redirects=False).status_code == 303
    r = client.get("/tickets/2")
    assert r.status_code == 200
    block = mistakes_block(r.text)
    details = details_blocks(block)
    assert len(details) == 1
    attrs, inner = details[0]
    assert not re.search(r"\bopen\b", attrs)
    assert CORRECT_LABEL in inner
    assert "$2$" in inner
    assert "$0$" not in inner
    text = visible_text(re.sub(r"<summary.*?</summary>", "", inner, flags=re.S))
    assert text.replace(CORRECT_LABEL, "").strip() == "$2$"
    assert CORRECT_LABEL not in block.replace(inner, "")


@pytest.mark.parametrize("path", ["/test/1", "/results/1", "/results"])
def test_ac16_correct_answer_and_explanation_hidden_outside_ticket(client, submit_s1, path):
    submit_s1(client)
    page = client.get(path).text
    assert "1 + n^{-1}" not in page
    assert CORRECT_LABEL not in page
    assert "<details" not in page


def test_ac17_explanation_validation(sample_data):
    assert validate(sample_data) == []
    no_field = copy.deepcopy(sample_data)
    del no_field["tickets"][0]["questions"][1]["explanation_tex"]
    assert validate(no_field) == []
    for bad in ("", "  ", 5):
        broken = copy.deepcopy(sample_data)
        broken["tickets"][0]["questions"][1]["explanation_tex"] = bad
        errors = validate(broken)
        assert errors, repr(bad)
        assert any("explanation_tex" in e for e in errors), repr(bad)


def test_ac18_v2_database_migrated_and_details_shown(db_path, submit_s1):
    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE questions_v2 (
            id INTEGER PRIMARY KEY,
            ticket_id INTEGER NOT NULL REFERENCES tickets(id),
            text_tex TEXT NOT NULL,
            options_json TEXT NOT NULL,
            correct_index INTEGER NOT NULL
        );
        INSERT INTO questions_v2 SELECT id, ticket_id, text_tex, options_json, correct_index FROM questions;
        DROP TABLE questions;
        ALTER TABLE questions_v2 RENAME TO questions;
        """
    )
    con.commit()
    assert "explanation_tex" not in [r[1] for r in con.execute("PRAGMA table_info(questions)")]
    con.close()

    client = TestClient(create_app(db_path))

    con = sqlite3.connect(db_path)
    columns = [r[1] for r in con.execute("PRAGMA table_info(questions)")]
    con.close()
    assert "explanation_tex" in columns

    submit_s1(client)
    r = client.get("/tickets/1")
    assert r.status_code == 200
    assert "Разбор" in mistakes_block(r.text)
    assert score_vals(client.get("/results/1").text)[0] == "67%"
