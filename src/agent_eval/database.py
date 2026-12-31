import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

MAX_ROWS = 50
MAX_SQL_SECONDS = 5.0

SCHEMA = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    amount INTEGER NOT NULL, -- 金额，单位：元
    status TEXT NOT NULL -- paid 已支付, pending 待支付, cancelled 已取消
);
"""

CUSTOMERS = [(1, "张三"), (2, "李四"), (3, "王五")]

ORDERS = [
    (1, 1, 500, "paid"),
    (2, 1, 300, "paid"),
    (3, 2, 400, "paid"),
    (4, 3, 200, "paid"),
    (5, 3, 100, "paid"),
    (6, 2, 1000, "pending"),
    (7, 3, 250, "cancelled"),
    (8, 1, 50, "pending"),
]


def create_database(path: Path) -> None:
    """创建示例订单库。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(SCHEMA)
        connection.executemany("INSERT INTO customers VALUES (?, ?)", CUSTOMERS)
        connection.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", ORDERS)
        connection.commit()


def open_readonly(path: Path) -> sqlite3.Connection:
    """以只读方式打开数据库，并禁止通过 ATTACH 访问其他数据库文件。"""
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    connection.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
    return connection


def get_schema(path: Path) -> str:
    """返回所有表的建表语句。"""
    with closing(open_readonly(path)) as connection:
        rows = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    return "\n".join(row[0] for row in rows)


def run_sql(path: Path, sql: str) -> str:
    """执行只读 SQL，以 JSON 字符串返回列名和最多 MAX_ROWS 行数据。"""
    deadline = time.monotonic() + MAX_SQL_SECONDS
    with closing(open_readonly(path)) as connection:
        # SQLite 每执行 10000 条指令检查一次，超时则中断查询
        connection.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
        cursor = connection.execute(sql)
        rows = cursor.fetchmany(MAX_ROWS)
        columns = [column[0] for column in cursor.description or []]
    return json.dumps(
        {"columns": columns, "rows": rows}, ensure_ascii=False, default=str
    )
