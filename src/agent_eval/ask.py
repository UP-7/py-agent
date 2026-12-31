import argparse
import asyncio
import sys

from openai import OpenAIError

from agent_eval.agent import AgentError, run_agent
from agent_eval.config import ConfigError, create_client, ensure_database


def main() -> None:
    parser = argparse.ArgumentParser(description="向订单 Agent 提问")
    parser.add_argument("question", help="要问的问题")
    args = parser.parse_args()

    try:
        client = create_client()
    except ConfigError as error:
        sys.exit(str(error))
    db_path = ensure_database()
    try:
        result = asyncio.run(run_agent(client, db_path, args.question))
    except (AgentError, OpenAIError) as error:
        sys.exit(f"运行失败：{error}")

    for number, step in enumerate(result.steps, start=1):
        print(f"--- 第 {number} 步：{step.name} {step.arguments}")
        print(step.result)
    print(f"=== 答案：{result.answer}")
