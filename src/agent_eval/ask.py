import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

from agent_eval.agent import AgentError, run_agent
from agent_eval.database import create_database

DB_PATH = Path("data/orders.db")


def main() -> None:
    parser = argparse.ArgumentParser(description="向订单 Agent 提问")
    parser.add_argument("question", help="要问的问题")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        sys.exit("请先在 .env 中填写 DEEPSEEK_API_KEY")

    if not DB_PATH.exists():
        create_database(DB_PATH)

    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com", timeout=60)
    try:
        result = run_agent(client, DB_PATH, args.question)
    except (AgentError, OpenAIError) as error:
        sys.exit(f"运行失败：{error}")

    for number, step in enumerate(result.steps, start=1):
        print(f"--- 第 {number} 步：{step.name} {step.arguments}")
        print(step.result)
    print(f"=== 答案：{result.answer}")
