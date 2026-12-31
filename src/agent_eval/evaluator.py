import asyncio
import time
from collections.abc import Awaitable, Callable
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, Field

from agent_eval.agent import AgentError, AgentResult, ToolStep
from agent_eval.failure import FailureType, classify_wrong_answer
from agent_eval.models import EvalCase

Agent = Callable[[str], Awaitable[AgentResult]]


class CaseResult(BaseModel):
    """一条用例的评测结果。"""

    case: EvalCase
    status: Literal["passed", "failed", "error"]
    answer: str | None = None
    error: str | None = None
    failure: FailureType | None = None  # 没答对的原因，答对时为 None
    steps: list[ToolStep] = Field(default_factory=list)
    seconds: float


def is_correct(expected: str, answer: str) -> bool:
    """文字完全相同，或数值相等（如 1500 和 1,500.00），就算答对。"""
    expected, answer = expected.strip(), answer.strip()
    if expected == answer:
        return True
    try:
        return Decimal(expected.replace(",", "")) == Decimal(answer.replace(",", ""))
    except InvalidOperation:
        return False


async def evaluate_case(
    agent: Agent, case: EvalCase, semaphore: asyncio.Semaphore, timeout: float
) -> CaseResult:
    """运行一条用例并评分。任何异常都记为 error，不影响其他用例。"""
    async with semaphore:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(timeout):
                result = await agent(case.question)
        except TimeoutError:
            return CaseResult(
                case=case,
                status="error",
                error=f"超过 {timeout} 秒未完成",
                failure="timeout",
                seconds=time.perf_counter() - started,
            )
        except AgentError as error:
            return CaseResult(
                case=case,
                status="error",
                error=str(error),
                failure="step_limit",
                steps=error.steps,
                seconds=time.perf_counter() - started,
            )
        except Exception as error:
            return CaseResult(
                case=case,
                status="error",
                error=f"{type(error).__name__}: {error}",
                failure="system_error",
                seconds=time.perf_counter() - started,
            )

        correct = is_correct(case.expected, result.answer)
        return CaseResult(
            case=case,
            status="passed" if correct else "failed",
            answer=result.answer,
            failure=None
            if correct
            else classify_wrong_answer(case.expected, result.answer, result.steps),
            steps=result.steps,
            seconds=time.perf_counter() - started,
        )


async def evaluate(
    agent: Agent,
    cases: list[EvalCase],
    concurrency: int = 4,
    timeout: float = 120,
    on_result: Callable[[int, CaseResult], Awaitable[None]] | None = None,
) -> list[CaseResult]:
    """并发运行所有用例，同时最多运行 concurrency 条，结果顺序与用例一致。

    每完成一条就调用一次 on_result，传入它是第几条（从 0 开始）和它的结果。
    """
    semaphore = asyncio.Semaphore(concurrency)

    async def run_one(position: int, case: EvalCase) -> CaseResult:
        result = await evaluate_case(agent, case, semaphore, timeout)
        if on_result:
            await on_result(position, result)
        return result

    return await asyncio.gather(
        *(run_one(position, case) for position, case in enumerate(cases))
    )
