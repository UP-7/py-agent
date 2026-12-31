import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any
from datetime import date

from openai import AsyncOpenAI
from pydantic import BaseModel

from agent_eval.database import get_schema, run_sql

MODEL = "deepseek-flash"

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


class AgentError(Exception):
    """Agent 未能得出答案。"""


class ToolStep(BaseModel):
    """一次工具调用的记录。"""

    name: str
    arguments: str
    result: str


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
        return f"错误：没有名为 {name} 的工具"
    except (sqlite3.Error, json.JSONDecodeError, KeyError, TypeError) as error:
        return f"错误：{type(error).__name__}: {error}"


async def run_agent(
    client: AsyncOpenAI, db_path: Path, question: str, max_steps: int = 8
) -> AgentResult:
    """循环调用模型和工具，直到模型给出答案，或模型调用次数达到 max_steps。"""
    messages: list[Any] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    steps: list[ToolStep] = []

    for _ in range(max_steps):
        response = await client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOLS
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

    raise AgentError(f"调用模型 {max_steps} 次后仍未得出答案")
