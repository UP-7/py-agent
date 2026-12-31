"""对比两次评测，找出变好和变差的题。"""

from pydantic import BaseModel

from agent_eval.evaluator import CaseResult
from agent_eval.storage import Run, RunSummary


class CaseChange(BaseModel):
    """一道题在两次评测中的不同结果。"""

    id: str
    before: CaseResult
    after: CaseResult


class Comparison(BaseModel):
    """两次评测的差别。"""

    before: RunSummary
    after: RunSummary
    improved: list[CaseChange]  # 之前没答对，现在答对了
    regressed: list[CaseChange]  # 之前答对，现在没答对
    both_passed: int
    both_not_passed: int
    skipped: list[str]  # 只在一次评测里出现，或题目、标准答案改过，无法对比


def compare_runs(before: Run, after: Run) -> Comparison:
    """逐题对比，只比较题目和标准答案都没变的题。"""
    before_results = {result.case.id: result for result in before.results}
    after_results = {result.case.id: result for result in after.results}

    improved: list[CaseChange] = []
    regressed: list[CaseChange] = []
    skipped: list[str] = []
    both_passed = both_not_passed = 0

    for case_id in before_results | after_results:
        old, new = before_results.get(case_id), after_results.get(case_id)
        if (
            old is None
            or new is None
            or old.case.question != new.case.question
            or old.case.expected != new.case.expected
        ):
            skipped.append(case_id)
            continue

        old_passed, new_passed = old.status == "passed", new.status == "passed"
        if old_passed and new_passed:
            both_passed += 1
        elif not old_passed and not new_passed:
            both_not_passed += 1
        else:
            change = CaseChange(id=case_id, before=old, after=new)
            (improved if new_passed else regressed).append(change)

    return Comparison(
        before=RunSummary.model_validate(before.model_dump()),
        after=RunSummary.model_validate(after.model_dump()),
        improved=improved,
        regressed=regressed,
        both_passed=both_passed,
        both_not_passed=both_not_passed,
        skipped=skipped,
    )
