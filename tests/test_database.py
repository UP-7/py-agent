import json
import sqlite3
from pathlib import Path

import pytest

from agent_eval.database import create_database, get_schema, run_sql


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "orders.db"
    create_database(path)
    return path


def test_schema_contains_tables(db_path: Path) -> None:
    schema = get_schema(db_path)

    assert "customers" in schema
    assert "orders" in schema


def test_run_sql_returns_rows(db_path: Path) -> None:
    result = run_sql(
        db_path,
        "SELECT COUNT(*) AS total, SUM(amount) AS amount FROM orders WHERE status = 'paid'",
    )

    assert json.loads(result) == {"columns": ["total", "amount"], "rows": [[17, 7720]]}


@pytest.mark.parametrize(
    "sql",
    ["DELETE FROM orders", "DROP TABLE orders", "ATTACH DATABASE ':memory:' AS other"],
)
def test_unsafe_sql_is_rejected(db_path: Path, sql: str) -> None:
    with pytest.raises(sqlite3.Error):
        run_sql(db_path, sql)


def test_endless_sql_is_interrupted(
    db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("agent_eval.database.MAX_SQL_SECONDS", 0.05)
    endless = (
        "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) "
        "SELECT COUNT(*) FROM n"
    )

    with pytest.raises(sqlite3.OperationalError, match="interrupted"):
        run_sql(db_path, endless)
