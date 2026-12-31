from pathlib import Path

from pydantic import ValidationError

from agent_eval.models import EvalCase


class CaseLoadError(Exception):
    """用例文件中存在不合法的内容。"""


def load_cases(path: Path) -> list[EvalCase]:
    """读取 JSONL 文件（每行一个 JSON），返回校验后的用例列表。"""
    cases: list[EvalCase] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                case = EvalCase.model_validate_json(line)
            except ValidationError as error:
                raise CaseLoadError(
                    f"{path} 第 {line_number} 行不合法：\n{error}"
                ) from error
            if case.id in seen:
                raise CaseLoadError(f"{path} 第 {line_number} 行 id 重复:`{case.id}`")
            seen.add(case.id)
            cases.append(case)

    return cases
