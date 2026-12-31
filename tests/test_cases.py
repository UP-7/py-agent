"""用参考 SQL 核对 cases/orders.jsonl 里的标准答案，防止出题时算错。"""

import json
from pathlib import Path

from agent_eval.database import create_database, run_sql
from agent_eval.evaluator import is_correct
from agent_eval.loader import load_cases

CASES_PATH = Path(__file__).parent.parent / "cases" / "orders.jsonl"

REFERENCE_SQL = {
    "count-all": "SELECT COUNT(*) FROM orders",
    "count-paid": "SELECT COUNT(*) FROM orders WHERE status = 'paid'",
    "sum-paid": "SELECT SUM(amount) FROM orders WHERE status = 'paid'",
    "top-customer": """
        SELECT c.name FROM customers c JOIN orders o ON o.customer_id = c.id
        WHERE o.status = 'paid' GROUP BY c.id ORDER BY SUM(o.amount) DESC LIMIT 1
    """,
    "never-ordered": """
        SELECT COUNT(*) FROM customers WHERE id NOT IN (SELECT customer_id FROM orders)
    """,
    "november-sales": """
        SELECT SUM(amount) FROM orders
        WHERE status = 'paid' AND created_at LIKE '2026-11-%'
    """,
    "top-product": """
        SELECT p.name FROM order_items i
        JOIN orders o ON o.id = i.order_id JOIN products p ON p.id = i.product_id
        WHERE o.status = 'paid' GROUP BY p.id ORDER BY SUM(i.quantity) DESC LIMIT 1
    """,
    "top-3-customers": """
        SELECT c.name FROM customers c JOIN orders o ON o.customer_id = c.id
        WHERE o.status = 'paid' GROUP BY c.id ORDER BY SUM(o.amount) DESC LIMIT 3
    """,
    "never-paid": """
        SELECT c.name FROM customers c JOIN orders o ON o.customer_id = c.id
        GROUP BY c.id HAVING SUM(o.status = 'paid') = 0 ORDER BY c.id
    """,
    "category-sales": """
        SELECT SUM(i.quantity * i.unit_price) FROM order_items i
        JOIN orders o ON o.id = i.order_id JOIN products p ON p.id = i.product_id
        WHERE o.status = 'paid' AND p.category = '外设'
    """,
    "orders-with-accessory": """
        SELECT SUM(amount) FROM orders WHERE status = 'paid' AND id IN (
            SELECT i.order_id FROM order_items i JOIN products p ON p.id = i.product_id
            WHERE p.category = '配件'
        )
    """,
    "december-drop": """
        SELECT ROUND(100.0 * (nov - dec) / nov, 1) FROM (
            SELECT SUM(amount * (created_at LIKE '2026-11-%')) AS nov,
                   SUM(amount * (created_at LIKE '2026-12-%')) AS dec
            FROM orders WHERE status = 'paid'
        )
    """,
}

# 数据库里没有答案的题，无法用 SQL 核对
WITHOUT_SQL = {"no-such-data"}


def test_expected_answers_match_database(tmp_path: Path) -> None:
    db_path = tmp_path / "orders.db"
    create_database(db_path)
    cases = {case.id: case for case in load_cases(CASES_PATH)}
    assert set(cases) == set(REFERENCE_SQL) | WITHOUT_SQL

    wrong = {}
    for case_id, sql in REFERENCE_SQL.items():
        rows = json.loads(run_sql(db_path, sql))["rows"]
        actual = "、".join(str(row[0]) for row in rows)
        if not is_correct(cases[case_id].expected, actual):
            wrong[case_id] = (cases[case_id].expected, actual)
    assert wrong == {}
