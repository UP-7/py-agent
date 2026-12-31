import asyncio
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agent_eval.agent import AgentConfig, AgentResult
from agent_eval.api import app
from agent_eval.config import ConfigError
from agent_eval.evaluator import Agent
from agent_eval.models import EvalCase


@asynccontextmanager
async def open_fake_agent(config: AgentConfig) -> AsyncIterator[Agent]:
    """不调用模型，永远回答 8。"""

    async def agent(question: str) -> AgentResult:
        return AgentResult(answer="8", steps=[])

    yield agent


@asynccontextmanager
async def open_stuck_agent(config: AgentConfig) -> AsyncIterator[Agent]:
    """第一题立刻回答，其他题一直不回答。"""

    async def agent(question: str) -> AgentResult:
        if question != "第一题":
            await asyncio.sleep(60)
        return AgentResult(answer="8", steps=[])

    yield agent


@asynccontextmanager
async def open_broken_agent(config: AgentConfig) -> AsyncIterator[Agent]:
    raise ConfigError("缺少 Key")
    yield


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """测试使用临时题目、临时成绩库和假 Agent。"""
    cases = [
        EvalCase(id="a", question="第一题", expected="8", difficulty="easy"),
        EvalCase(id="b", question="第二题", expected="5", difficulty="easy"),
        EvalCase(id="c", question="第三题", expected="1500", difficulty="medium"),
        EvalCase(id="d", question="第四题", expected="张三", difficulty="hard"),
    ]
    cases_path = tmp_path / "cases.jsonl"
    cases_path.write_text(
        "\n".join(case.model_dump_json() for case in cases), encoding="utf-8"
    )
    monkeypatch.setattr("agent_eval.api.CASES_PATH", cases_path)
    monkeypatch.setattr("agent_eval.api.RUNS_DB_PATH", tmp_path / "runs.db")
    monkeypatch.setattr("agent_eval.api.open_agent", open_fake_agent)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def wait_for(
    client: TestClient, run_id: int, key: str, unwanted: object
) -> dict[str, Any]:
    """反复查询，直到 key 的值不再是 unwanted。"""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get(f"/runs/{run_id}").json()
        if body[key] != unwanted:
            return body
        time.sleep(0.01)
    pytest.fail(f"等待超时，{key} 仍是 {unwanted}")


def test_health(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_run_finishes_in_background(client: TestClient) -> None:
    response = client.post("/runs", json={"difficulty": "easy"})

    assert response.status_code == 202
    submitted = response.json()
    assert (submitted["id"], submitted["status"]) == (1, "running")
    assert (submitted["completed"], submitted["score"]) == (0, None)

    body = wait_for(client, 1, "status", "running")
    assert body["status"] == "finished"
    assert (body["total"], body["completed"], body["passed"]) == (2, 2, 1)
    assert body["score"] == 0.5
    assert [result["status"] for result in body["results"]] == ["passed", "failed"]


def test_progress_and_interruption(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("agent_eval.api.open_agent", open_stuck_agent)
    with TestClient(app) as client:
        client.post("/runs", json={})
        body = wait_for(client, 1, "completed", 0)
        assert (body["status"], body["completed"], body["total"]) == ("running", 1, 4)

    with TestClient(app) as client:
        body = client.get("/runs/1").json()
        assert (body["status"], body["completed"]) == ("interrupted", 1)
        assert body["score"] is None


def test_run_error_is_recorded(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("agent_eval.api.open_agent", open_broken_agent)
    client.post("/runs", json={})

    body = wait_for(client, 1, "status", "running")
    assert (body["status"], body["error"]) == ("error", "缺少 Key")


def test_list_runs_newest_first(client: TestClient) -> None:
    assert client.get("/runs").json() == []
    for run_id, difficulty in [(1, "easy"), (2, "hard")]:
        client.post("/runs", json={"difficulty": difficulty})
        wait_for(client, run_id, "status", "running")

    runs = client.get("/runs").json()
    assert [(run["id"], run["total"], run["score"]) for run in runs] == [
        (2, 1, 0.0),
        (1, 2, 0.5),
    ]
    assert [run["id"] for run in client.get("/runs?limit=1").json()] == [2]


@pytest.mark.parametrize(
    "body",
    [
        {"difficulty": "super"},
        {"concurrency": 0},
        {"concurrency": 11},
        {"agent": "nobody"},
    ],
)
def test_invalid_request_is_rejected(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post("/runs", json=body).status_code == 422


def test_missing_run_returns_404(client: TestClient) -> None:
    assert client.get("/runs/999").status_code == 404


def test_compare_runs(client: TestClient) -> None:
    client.post("/runs", json={"agent": "no-format"})
    client.post("/runs", json={"difficulty": "easy"})
    for run_id in (1, 2):
        wait_for(client, run_id, "status", "running")

    body = client.get("/compare?before=1&after=2").json()

    assert (body["before"]["agent"], body["after"]["agent"]) == ("no-format", "default")
    assert (body["improved"], body["regressed"]) == ([], [])
    assert (body["both_passed"], body["both_not_passed"]) == (1, 1)
    assert body["skipped"] == ["c", "d"]
    assert client.get("/compare?before=1&after=999").status_code == 404


def test_unfinished_run_cannot_be_compared(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("agent_eval.api.open_agent", open_broken_agent)
    client.post("/runs", json={})
    wait_for(client, 1, "status", "running")

    assert client.get("/compare?before=1&after=1").status_code == 409
