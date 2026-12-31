import asyncio

import pytest

from agent_eval.agent import AgentError, AgentResult, ToolStep
from agent_eval.evaluator import evaluate, is_correct
from agent_eval.models import EvalCase


def make_case(case_id: str, expected: str = "1") -> EvalCase:
    return EvalCase(id=case_id, question=case_id, expected=expected)


@pytest.mark.parametrize(
    ("expected", "answer", "correct"),
    [
        ("张三", " 张三\n", True),
        ("1500", "1,500.00", True),
        ("1500", "1501", False),
        ("张三", "李四", False),
        ("8", "8 个", False),
    ],
)
def test_is_correct(expected: str, answer: str, correct: bool) -> None:
    assert is_correct(expected, answer) is correct


def test_one_bad_case_does_not_affect_others() -> None:
    async def agent(question: str) -> AgentResult:
        if question == "crash":
            raise RuntimeError("出错了")
        if question == "stuck":
            raise AgentError("次数用完", [ToolStep(name="x", arguments="", result="")])
        if question == "slow":
            await asyncio.sleep(10)
        return AgentResult(answer="1", steps=[])

    cases = [
        make_case("crash"),
        make_case("slow"),
        make_case("stuck"),
        make_case("wrong", expected="2"),
        make_case("right"),
    ]
    results = asyncio.run(evaluate(agent, cases, timeout=0.05))

    assert [(result.case.id, result.status, result.failure) for result in results] == [
        ("crash", "error", "system_error"),
        ("slow", "error", "timeout"),
        ("stuck", "error", "step_limit"),
        ("wrong", "failed", "no_query"),
        ("right", "passed", None),
    ]
    assert len(results[2].steps) == 1


def test_concurrency_is_limited() -> None:
    running = 0
    max_running = 0

    async def agent(question: str) -> AgentResult:
        nonlocal running, max_running
        running += 1
        max_running = max(max_running, running)
        await asyncio.sleep(0.01)
        running -= 1
        return AgentResult(answer="1", steps=[])

    cases = [make_case(str(number)) for number in range(6)]
    asyncio.run(evaluate(agent, cases, concurrency=2))

    assert max_running == 2
