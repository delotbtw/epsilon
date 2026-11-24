import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ["EPSILON_DB"] = str(Path(tempfile.mkdtemp(prefix="epsilon-test-")) / "import.db")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402
from seed import load  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "sample.json"

S1 = {"q_1": "0", "q_2": "0", "q_3": "2"}
S1_FIXED = {"q_1": "0", "q_2": "1", "q_3": "2"}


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
def submit_s1():
    def _submit(c, data=None):
        return c.post("/test/1", data=S1 if data is None else data, follow_redirects=False)

    return _submit
