import argparse
import sys
from pathlib import Path

from agent_eval.loader import CaseLoadError, load_cases


def main() -> None:
    parser = argparse.ArgumentParser(description="读取并校验评测用例")
    parser.add_argument("path", type=Path, help="JSONL 用例文件路径")
    args = parser.parse_args()

    try:
        cases = load_cases(args.path)
    except (CaseLoadError, OSError) as error:
        sys.exit(f"加载失败：{error}")

    for case in cases:
        print(f"[{case.difficulty}] {case.id}: {case.question}")
    print(f"共 {len(cases)} 条用例，校验通过")
