import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from agent_eval.agent import AGENTS, AgentConfig, AgentName, AgentResult
from agent_eval.compare import Comparison, compare_runs
from agent_eval.config import create_client, ensure_database, get_runs_db_url
from agent_eval.evaluator import Agent, CaseResult, evaluate
from agent_eval.loader import load_cases
from agent_eval.models import EvalCase
from agent_eval.runner import answer_question
from agent_eval.storage import Run, RunStore, RunSummary

CASES_PATH = Path("cases/orders.jsonl")

logger = logging.getLogger(__name__)

# 正在后台运行的评测。必须保留引用，否则 Python 可能中途回收任务
background_tasks: set[asyncio.Task[None]] = set()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """服务启动时打开成绩库，并处理上次没跑完的评测。"""
    store = RunStore(get_runs_db_url())
    store.mark_interrupted()
    app.state.store = store
    yield


app = FastAPI(title="Agent 离线评测服务", lifespan=lifespan)


class RunRequest(BaseModel):
    """提交评测时可以填写的内容。"""

    difficulty: Literal["easy", "medium", "hard"] | None = None
    concurrency: int = Field(default=4, ge=1, le=10)
    agent: AgentName = "default"


@asynccontextmanager
async def open_agent(config: AgentConfig) -> AsyncIterator[Agent]:
    """借出一个 Agent，用完后关闭模型客户端。"""
    async with create_client() as client:
        db_path = ensure_database()

        async def agent(question: str) -> AgentResult:
            return await answer_question(client, db_path, question, config)

        yield agent


def get_store(request: Request) -> RunStore:
    """为接口提供启动时打开的成绩库。"""
    return request.app.state.store


async def execute_run(
    store: RunStore,
    run_id: int,
    cases: list[EvalCase],
    concurrency: int,
    config: AgentConfig,
) -> None:
    """在后台运行评测，每完成一道题就保存一次。"""

    async def save(position: int, result: CaseResult) -> None:
        await asyncio.to_thread(store.add_result, run_id, position, result)

    try:
        async with open_agent(config) as agent:
            await evaluate(agent, cases, concurrency, on_result=save)
        await asyncio.to_thread(store.finish, run_id, "finished")
    except Exception as error:
        logger.exception("评测 %s 运行出错", run_id)
        await asyncio.to_thread(store.finish, run_id, "error", str(error))


@app.get("/health")
def health() -> dict[str, str]:
    """检查服务是否正常运行。"""
    return {"status": "ok"}


@app.post("/runs", status_code=202)
async def create_run(
    request: RunRequest, store: Annotated[RunStore, Depends(get_store)]
) -> RunSummary:
    """提交一次评测，立刻返回编号，评测在后台运行。"""
    cases = load_cases(CASES_PATH)
    if request.difficulty:
        cases = [case for case in cases if case.difficulty == request.difficulty]
    if not cases:
        raise HTTPException(status_code=400, detail="没有可运行的用例")

    run = await asyncio.to_thread(store.create, len(cases), request.agent)
    task = asyncio.create_task(
        execute_run(store, run.id, cases, request.concurrency, AGENTS[request.agent])
    )
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)
    return run


@app.get("/runs")
def list_runs(
    store: Annotated[RunStore, Depends(get_store)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[RunSummary]:
    """查看最近的评测，新的在前。"""
    return store.list_recent(limit)


@app.get("/runs/{run_id}")
def get_run(run_id: int, store: Annotated[RunStore, Depends(get_store)]) -> Run:
    """按编号查看一次评测的进度和成绩。"""
    run = store.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"没有编号为 {run_id} 的评测")
    return run


@app.get("/compare")
def compare(
    before: int, after: int, store: Annotated[RunStore, Depends(get_store)]
) -> Comparison:
    """对比两次评测，before 和 after 是评测编号。"""
    runs = [get_run(before, store), get_run(after, store)]
    for run in runs:
        if run.status != "finished":
            raise HTTPException(status_code=409, detail=f"评测 {run.id} 没有正常跑完")
    return compare_runs(*runs)
