import asyncio
import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, Literal

from openai import AsyncOpenAI
from pydantic import BaseModel

from agent_eval.database import get_schema, run_sql

MODEL = "deepseek-flash"

# 工具出错时，返回给模型的文字都以它开头
TOOL_ERROR_PREFIX = "错误："

SYSTEM_PROMPT = """你是订单数据分析助手，通过查询 SQLite 数据库回答问题。
先查看表结构，再编写 SQL 查询，不要猜测数据。
最终只输出答案本身，不要解释，不要带单位。"""

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_schema",
            "description": "查看数据库中所有表的结构",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_sql",
            "description": "执行一条只读 SQL 查询并返回结果",
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string", "description": "SELECT 语句"}},
                "required": ["sql"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_date",
            "description": "获取今天的日期，格式为 YYYY-MM-DD",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
]


class AgentConfig(BaseModel):
    """一种 Agent 的设置：用哪种写法、提示词、能用哪些工具、最多调用几次模型。"""

    framework: Literal["handwritten", "langgraph"] = "handwritten"
    prompt: str = SYSTEM_PROMPT
    tools: list[str] = ["get_schema", "run_sql", "get_date"]
    max_steps: int = 8


AgentName = Literal["default", "langgraph", "no-format", "few-steps"]

AGENTS: dict[AgentName, AgentConfig] = {
    "default": AgentConfig(),
    "langgraph": AgentConfig(framework="langgraph"),
    # 下面两种是故意变弱的，用来产生错题
    "no-format": AgentConfig(
        prompt="你是订单数据分析助手，通过查询 SQLite 数据库回答问题。"
    ),
    "few-steps": AgentConfig(
        prompt="""你是订单数据分析助手，通过查询 SQLite 数据库回答问题。
最终只输出答案本身，不要解释，不要带单位。""",
        tools=["run_sql"],
        max_steps=3,
    ),
}


class ToolStep(BaseModel):
    """一次工具调用的记录。"""

    name: str
    arguments: str
    result: str


class AgentError(Exception):
    """Agent 用完了调用次数，仍未得出答案。"""

    def __init__(self, message: str, steps: list[ToolStep]) -> None:
        super().__init__(message)
        self.steps = steps


class AgentResult(BaseModel):
    answer: str
    steps: list[ToolStep]


def call_tool(db_path: Path, name: str, arguments: str) -> str:
    """执行模型请求的工具。出错时返回错误文字，让模型有机会自行修正。"""
    try:
        if name == "get_schema":
            return get_schema(db_path)
        if name == "run_sql":
            return run_sql(db_path, json.loads(arguments)["sql"])
        if name == "get_date":
            return date.today().isoformat()
        return f"{TOOL_ERROR_PREFIX}没有名为 {name} 的工具"
    except (sqlite3.Error, json.JSONDecodeError, KeyError, TypeError) as error:
        return f"{TOOL_ERROR_PREFIX}{type(error).__name__}: {error}"


async def run_agent(
    client: AsyncOpenAI,
    db_path: Path,
    question: str,
    config: AgentConfig = AGENTS["default"],
) -> AgentResult:
    """循环调用模型和工具，直到模型给出答案，或模型调用次数达到上限。"""
    tools = [tool for tool in TOOLS if tool["function"]["name"] in config.tools]
    messages: list[Any] = [
        {"role": "system", "content": config.prompt},
        {"role": "user", "content": question},
    ]
    steps: list[ToolStep] = []

    for _ in range(config.max_steps):
        response = await client.chat.completions.create(
            model=MODEL, messages=messages, tools=tools
        )
        message = response.choices[0].message

        if not message.tool_calls:
            return AgentResult(answer=(message.content or "").strip(), steps=steps)

        messages.append(message.model_dump(exclude_none=True))
        for tool_call in message.tool_calls:
            name = tool_call.function.name
            arguments = tool_call.function.arguments
            result = await asyncio.to_thread(call_tool, db_path, name, arguments)
            steps.append(ToolStep(name=name, arguments=arguments, result=result))
            messages.append(
                {"role": "tool", "tool_call_id": tool_call.id, "content": result}
            )

    raise AgentError(f"调用模型 {config.max_steps} 次后仍未得出答案", steps)
