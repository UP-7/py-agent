import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import AsyncOpenAI

from agent_eval.database import create_database

DB_PATH = Path("data/orders.db")


def create_client() -> AsyncOpenAI:
    """从 .env 读取 Key 并创建模型客户端。限流和网络错误由 SDK 自动重试。"""
    load_dotenv()
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        sys.exit("请先在 .env 中填写 DEEPSEEK_API_KEY")
    return AsyncOpenAI(
        api_key=api_key,
        base_url="https://api.deepseek.com",
        timeout=60,
        max_retries=3,
    )


def ensure_database() -> Path:
    """确保示例订单库存在，返回它的路径。"""
    if not DB_PATH.exists():
        create_database(DB_PATH)
    return DB_PATH
