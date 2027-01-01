"""用同样的假模型回复，检查手写版和 LangGraph 版的行为是否一致。"""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from openai.types.chat import ChatCompletion

from agent_eval.agent import AgentConfig, AgentError
from agent_eval.database import create_database
from agent_eval.runner import answer_question

FRAMEWORKS = ["handwritten", "langgraph"]


def reply(content: str | None = None, sql: str | None = None) -> ChatCompletion:
    """构造一条模型回复：给出答案，或要求执行 SQL。"""
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if sql is not None:
        function = {"name": "run_sql", "arguments": f'{{"sql": "{sql}"}}'}
        message["tool_calls"] = [{"id": "1", "type": "function", "function": function}]
    choice = {"index": 0, "finish_reason": "stop", "message": message}
    return ChatCompletion.model_validate(
        {
            "id": "1",
            "created": 0,
            "model": "fake",
            "object": "chat.completion",
            "choices": [choice],
        }
    )


class FakeClient:
    """按顺序返回准备好的回复，并记录每次收到的消息。"""

    def __init__(self, replies: list[ChatCompletion]) -> None:
        self.replies = list(replies)
        self.received: list[list[str]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, messages: list[Any], **_: Any) -> ChatCompletion:
        self.received.append([message["role"] for message in messages])
        return self.replies.pop(0)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "orders.db"
    create_database(path)
    return path


@pytest.mark.parametrize("framework", FRAMEWORKS)
def test_agent_uses_tool_then_answers(db_path: Path, framework: Any) -> None:
    client: Any = FakeClient(
        [reply(sql="SELECT COUNT(*) FROM orders"), reply(content=" 24 ")]
    )
    config = AgentConfig(framework=framework)

    result = asyncio.run(answer_question(client, db_path, "几个订单？", config))

    assert result.answer == "24"
    assert [step.name for step in result.steps] == ["run_sql"]
    assert "[[24]]" in result.steps[0].result
    assert client.received == [
        ["system", "user"],
        ["system", "user", "assistant", "tool"],
    ]


@pytest.mark.parametrize("framework", FRAMEWORKS)
def test_agent_stops_at_limit(db_path: Path, framework: Any) -> None:
    client: Any = FakeClient([reply(sql="SELECT 1")] * 5)
    config = AgentConfig(framework=framework, max_steps=3)

    with pytest.raises(AgentError, match="3 次") as caught:
        asyncio.run(answer_question(client, db_path, "问题", config))

    assert len(client.received) == 3
    assert len(caught.value.steps) == 3
