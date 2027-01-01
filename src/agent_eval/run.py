import argparse
import asyncio
import sys
import time
from collections import Counter
from pathlib import Path

from agent_eval.agent import AGENTS, AgentResult
from agent_eval.config import ConfigError, create_client, ensure_database
from agent_eval.evaluator import evaluate
from agent_eval.failure import FAILURE_LABELS
from agent_eval.loader import CaseLoadError, load_cases
from agent_eval.runner import answer_question


def main() -> None:
    parser = argparse.ArgumentParser(description="批量评测订单 Agent")
    parser.add_argument("path", type=Path, help="JSONL 用例文件路径")
    parser.add_argument("--concurrency", type=int, default=4, help="同时运行几条用例")
    parser.add_argument(
        "--difficulty", choices=["easy", "medium", "hard"], help="只跑哪个难度"
    )
    parser.add_argument(
        "--agent", choices=list(AGENTS), default="default", help="评测哪种 Agent"
    )
    args = parser.parse_args()
    if args.concurrency < 1:
        parser.error("--concurrency 不能小于 1")

    try:
        cases = load_cases(args.path)
    except (CaseLoadError, OSError) as error:
        sys.exit(f"加载失败：{error}")
    if args.difficulty:
        cases = [case for case in cases if case.difficulty == args.difficulty]
    if not cases:
        sys.exit("没有可运行的用例")

    try:
        client = create_client()
    except ConfigError as error:
        sys.exit(str(error))
    db_path = ensure_database()

    async def agent(question: str) -> AgentResult:
        return await answer_question(client, db_path, question, AGENTS[args.agent])

    started = time.perf_counter()
    results = asyncio.run(evaluate(agent, cases, args.concurrency))
    seconds = time.perf_counter() - started

    for result in results:
        print(f"[{result.status}] {result.case.id} ({result.seconds:.1f}s)")
        if result.status == "failed":
            print(f"    期望：{result.case.expected}")
            print(f"    实际：{result.answer}")
        elif result.status == "error":
            print(f"    错误：{result.error}")
        if result.failure:
            print(f"    原因：{FAILURE_LABELS[result.failure]}")

    passed = sum(result.status == "passed" for result in results)
    print(
        f"通过 {passed}/{len(results)}，得分 {passed / len(results):.0%}，总耗时 {seconds:.1f}s"
    )
    failures = Counter(result.failure for result in results if result.failure)
    for failure, count in failures.most_common():
        print(f"  {count} 题：{FAILURE_LABELS[failure]}")
    if passed < len(results):
        sys.exit(1)
