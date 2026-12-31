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

    assert json.loads(result) == {"columns": ["total", "amount"], "rows": [[5, 1500]]}


@pytest.mark.parametrize(
    "sql",
    ["DELETE FROM orders", "DROP TABLE orders", "ATTACH DATABASE ':memory:' AS other"],
)
def test_unsafe_sql_is_rejected(db_path: Path, sql: str) -> None:
    with pytest.raises(sqlite3.Error):
        run_sql(db_path, sql)
