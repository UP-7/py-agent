"""判断一道题为什么没答对。这里只用简单规则推测，结论不一定准确。"""

import re
from decimal import Decimal, InvalidOperation
from typing import Literal

from agent_eval.agent import TOOL_ERROR_PREFIX, ToolStep

FailureType = Literal[
    "timeout",
    "step_limit",
    "system_error",
    "wrong_format",
    "no_query",
    "sql_error",
    "wrong_query",
    "wrong_answer",
]

FAILURE_LABELS: dict[FailureType, str] = {
    "timeout": "超时",
    "step_limit": "调用次数用完，还没得出答案",
    "system_error": "程序或网络出错",
    "wrong_format": "提到了正确答案，但格式不符合要求",
    "no_query": "没有查询数据库",
    "sql_error": "最后一次 SQL 执行报错",
    "wrong_query": "查询结果里没有正确答案",
    "wrong_answer": "查到了正确答案，但回答错了",
}


def mentions(text: str, expected: str) -> bool:
    """文字里是否出现了标准答案。数字按数值比较，所以 18 不算提到了 8。"""
    try:
        number = Decimal(expected.replace(",", ""))
    except InvalidOperation:
        return all(part in text for part in expected.split("、"))
    found = re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))
    return any(Decimal(value) == abs(number) for value in found)


def classify_wrong_answer(
    expected: str, answer: str, steps: list[ToolStep]
) -> FailureType:
    """Agent 给出了答案但没答对时，根据答案和工具调用记录推测原因。"""
    if mentions(answer, expected):
        return "wrong_format"

    results = [step.result for step in steps if step.name == "run_sql"]
    if not results:
        return "no_query"
    if results[-1].startswith(TOOL_ERROR_PREFIX):
        return "sql_error"
    if any(mentions(result, expected) for result in results):
        return "wrong_answer"
    return "wrong_query"
