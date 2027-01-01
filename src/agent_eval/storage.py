from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import JSON, ForeignKey, create_engine, make_url, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from agent_eval.evaluator import CaseResult

RunStatus = Literal["running", "finished", "error", "interrupted"]


class Base(DeclarativeBase):
    """所有数据表的父类。"""


class RunRecord(Base):
    """数据库里的 runs 表，每行是一次评测。"""

    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime]  # UTC 时间
    agent: Mapped[str]
    status: Mapped[str]
    total: Mapped[int]
    error: Mapped[str | None]


class CaseResultRecord(Base):
    """数据库里的 case_results 表，每行是某次评测中一道题的结果。"""

    __tablename__ = "case_results"

    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str]
    data: Mapped[dict[str, Any]] = mapped_column(JSON)


class RunSummary(BaseModel):
    """一次评测的概况，不含每道题的详情。"""

    id: int
    created_at: datetime
    agent: str
    status: RunStatus
    total: int
    completed: int
    passed: int
    score: float | None  # 全部跑完才有得分
    error: str | None


class Run(RunSummary):
    """一次评测的概况，加上每道题的详情。"""

    results: list[CaseResult]


def to_summary(record: RunRecord, statuses: list[str]) -> RunSummary:
    """根据评测记录和已完成题目的状态，算出进度和得分。"""
    passed = statuses.count("passed")
    return RunSummary(
        id=record.id,
        created_at=record.created_at.replace(tzinfo=UTC),
        agent=record.agent,
        status=record.status,
        total=record.total,
        completed=len(statuses),
        passed=passed,
        score=passed / record.total if record.status == "finished" else None,
        error=record.error,
    )


class RunStore:
    """负责保存和读取评测成绩。"""

    def __init__(self, url: str) -> None:
        parsed = make_url(url)
        if parsed.get_backend_name() == "sqlite" and parsed.database:
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
        # pool_pre_ping：使用前先检查连接，数据库重启过就自动重连
        self.engine = create_engine(parsed, pool_pre_ping=True)
        Base.metadata.create_all(self.engine)

    def create(self, total: int, agent: str) -> RunSummary:
        """登记一次新的评测，返回带编号的概况。"""
        record = RunRecord(
            created_at=datetime.now(UTC).replace(tzinfo=None),
            agent=agent,
            status="running",
            total=total,
        )
        with Session(self.engine) as session:
            session.add(record)
            session.commit()
            return to_summary(record, [])

    def add_result(self, run_id: int, position: int, result: CaseResult) -> None:
        """保存一道题的结果。"""
        with Session(self.engine) as session:
            session.add(
                CaseResultRecord(
                    run_id=run_id,
                    position=position,
                    status=result.status,
                    data=result.model_dump(),
                )
            )
            session.commit()

    def finish(self, run_id: int, status: RunStatus, error: str | None = None) -> None:
        """把评测标记为结束。"""
        with Session(self.engine) as session:
            session.execute(
                update(RunRecord)
                .where(RunRecord.id == run_id)
                .values(status=status, error=error)
            )
            session.commit()

    def mark_interrupted(self) -> None:
        """把上次服务关闭时没跑完的评测标记为中断。"""
        with Session(self.engine) as session:
            session.execute(
                update(RunRecord)
                .where(RunRecord.status == "running")
                .values(status="interrupted")
            )
            session.commit()

    def get(self, run_id: int) -> Run | None:
        """按编号读取一次评测，不存在时返回 None。"""
        with Session(self.engine) as session:
            record = session.get(RunRecord, run_id)
            if record is None:
                return None
            rows = session.scalars(
                select(CaseResultRecord)
                .where(CaseResultRecord.run_id == run_id)
                .order_by(CaseResultRecord.position)
            ).all()
            summary = to_summary(record, [row.status for row in rows])
            return Run(
                **summary.model_dump(),
                results=[CaseResult.model_validate(row.data) for row in rows],
            )

    def list_recent(self, limit: int) -> list[RunSummary]:
        """读取最近的评测概况，新的在前。"""
        with Session(self.engine) as session:
            records = session.scalars(
                select(RunRecord).order_by(RunRecord.id.desc()).limit(limit)
            ).all()
            statuses: dict[int, list[str]] = {record.id: [] for record in records}
            rows = session.execute(
                select(CaseResultRecord.run_id, CaseResultRecord.status).where(
                    CaseResultRecord.run_id.in_(statuses)
                )
            )
            for run_id, status in rows:
                statuses[run_id].append(status)
            return [to_summary(record, statuses[record.id]) for record in records]
