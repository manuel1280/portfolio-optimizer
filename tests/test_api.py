import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main

EXAMPLE = Path(__file__).parent.parent / "examples" / "returns.csv"
client = TestClient(main.app)


def post(content: bytes, risk_level="1.0", max_weight="0.15"):
    return client.post(
        "/optimize-portfolio",
        files={"file": ("returns.csv", content, "text/csv")},
        data={"risk_level": risk_level, "max_weight": max_weight},
    )


def csv(header="date,A,B", row="0.01,-0.01", days=28) -> bytes:
    rows = [f"2024-02-{day:02d},{row}" for day in range(1, days + 1)]
    return "\n".join([header, *rows]).encode()


@pytest.mark.skipif(not EXAMPLE.exists(), reason="examples/returns.csv is not in the repo")
def test_example_from_the_exercise():
    response = post(EXAMPLE.read_bytes())

    assert response.status_code == 200
    assert list(response.json()) == ["optimal_portfolio"]
    weights = response.json()["optimal_portfolio"]
    assert len(weights) == 12
    assert sum(weights.values()) == pytest.approx(1, abs=1e-5)
    assert max(weights.values()) <= 0.15


def test_blank_first_row_is_ignored():
    lines = csv().decode().splitlines()
    lines.insert(1, "2024-01-31,,")
    assert post("\n".join(lines).encode(), "5", "1").status_code == 200


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "header"),
        (b"\xff\xfe\x00", "UTF-8"),
        (csv(header="date,A,A"), "repeated tickers"),
        (csv(days=5), "At least 20 days"),
        (csv(row="0.01,abc"), "must be a number"),
        (csv(row="0.01,"), "no data: B"),
        (csv(row="0.01,-5"), "decimals"),
        (csv(row="0.01,inf"), "decimals"),
        (csv(row="0.01,0.01,0.01"), "one value per ticker|dates"),
        (csv().replace(b"2024-02-02", b"2024-02-01"), "repeated dates"),
        (csv().replace(b"2024-02-02", b"yesterday"), "dates"),
    ],
)
def test_invalid_files_explain_the_problem(content, message):
    response = post(content, "5", "1")

    assert response.status_code == 422
    assert re.search(message, response.json()["detail"])


@pytest.mark.parametrize(
    ("risk_level", "max_weight"),
    [("0", "0.5"), ("-1", "0.5"), ("nan", "0.5"), ("1", "0"), ("1", "1.5"), ("1", "x")],
)
def test_invalid_parameters_are_rejected(risk_level, max_weight):
    assert post(csv(), risk_level, max_weight).status_code == 422


def test_file_over_the_limit(monkeypatch):
    monkeypatch.setattr(main, "MAX_FILE_BYTES", 10)
    assert post(csv()).status_code == 413


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_root_leads_to_the_documentation():
    response = client.get("/", follow_redirects=False)
    assert response.headers["location"] == "/docs"
