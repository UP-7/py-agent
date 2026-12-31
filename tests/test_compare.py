from datetime import UTC, datetime
from typing import Literal

from agent_eval.compare import compare_runs
from agent_eval.evaluator import CaseResult
from agent_eval.models import EvalCase
from agent_eval.storage import Run

Status = Literal["passed", "failed", "error"]


def make_result(case_id: str, status: Status, expected: str = "1") -> CaseResult:
    case = EvalCase(id=case_id, question=case_id, expected=expected)
    return CaseResult(case=case, status=status, seconds=1)


def make_run(run_id: int, results: list[CaseResult]) -> Run:
    passed = sum(result.status == "passed" for result in results)
    return Run(
        id=run_id,
        created_at=datetime.now(UTC),
        agent="default",
        status="finished",
        total=len(results),
        completed=len(results),
        passed=passed,
        score=passed / len(results),
        error=None,
        results=results,
    )


def test_compare_runs_groups_cases() -> None:
    before = make_run(
        1,
        [
            make_result("better", "failed"),
            make_result("worse", "passed"),
            make_result("good", "passed"),
            make_result("bad", "failed"),
            make_result("answer-changed", "passed", expected="8"),
            make_result("removed", "passed"),
        ],
    )
    after = make_run(
        2,
        [
            make_result("better", "passed"),
            make_result("worse", "error"),
            make_result("good", "passed"),
            make_result("bad", "error"),
            make_result("answer-changed", "failed", expected="24"),
            make_result("added", "passed"),
        ],
    )

    result = compare_runs(before, after)

    assert [change.id for change in result.improved] == ["better"]
    assert [change.id for change in result.regressed] == ["worse"]
    assert (result.both_passed, result.both_not_passed) == (1, 1)
    assert result.skipped == ["answer-changed", "removed", "added"]
