import pytest

from agent_eval.agent import ToolStep
from agent_eval.failure import FailureType, classify_wrong_answer, mentions


def sql_step(result: str) -> ToolStep:
    return ToolStep(name="run_sql", arguments="{}", result=result)


@pytest.mark.parametrize(
    ("text", "expected", "found"),
    [
        ("共有 **17 个**。", "17", True),
        ("总金额是 7,720 元", "7720", True),
        ("共有 18 个", "8", False),
        ("第一是张三，然后是李四", "张三、李四", True),
        ("只有张三", "张三、李四", False),
    ],
)
def test_mentions(text: str, expected: str, found: bool) -> None:
    assert mentions(text, expected) is found


@pytest.mark.parametrize(
    ("answer", "steps", "failure"),
    [
        ("共有 17 个", [sql_step('{"rows": [[17]]}')], "wrong_format"),
        ("无法查询", [], "no_query"),
        ("20", [sql_step("错误：no such column: price")], "sql_error"),
        ("20", [sql_step('{"rows": [[24]]}')], "wrong_query"),
        ("20", [sql_step('{"rows": [[17]]}')], "wrong_answer"),
    ],
)
def test_classify_wrong_answer(
    answer: str, steps: list[ToolStep], failure: FailureType
) -> None:
    assert classify_wrong_answer("17", answer, steps) == failure
