import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import create_app  # noqa: E402
from seed import load  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "sample.json"

SCENARIO_S = {"q_1": "0", "q_2": "0", "q_3": "2", "q_4": "0"}


@pytest.fixture
def sample_data():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def db_path(tmp_path, sample_data):
    path = tmp_path / "test.db"
    load(sample_data, str(path))
    return str(path)


@pytest.fixture
def client(db_path):
    return TestClient(create_app(db_path))


@pytest.fixture
def submit_scenario():
    def _submit(c):
        return c.post("/test", data=SCENARIO_S, follow_redirects=False)

    return _submit
