from pathlib import Path

from agent_eval.agent import ToolStep
from agent_eval.evaluator import CaseResult
from agent_eval.models import EvalCase
from agent_eval.storage import RunStore


def make_result(case_id: str) -> CaseResult:
    return CaseResult(
        case=EvalCase(id=case_id, question="问题", expected="张三", tags=["join"]),
        status="passed",
        answer="张三",
        steps=[ToolStep(name="run_sql", arguments="{}", result="张三")],
        seconds=1.5,
    )


def test_run_survives_reopening(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'data' / 'runs.db'}"
    first, second = make_result("a"), make_result("b")

    store = RunStore(url)
    run_id = store.create(total=2, agent="no-format").id
    store.add_result(run_id, 1, second)
    store.add_result(run_id, 0, first)
    store.finish(run_id, "finished")

    run = RunStore(url).get(run_id)
    assert run is not None
    assert run.results == [first, second]
    assert (run.agent, run.status, run.score) == ("no-format", "finished", 1.0)
