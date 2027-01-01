"""用 LangGraph 写的 Agent，和 agent.py 里手写的循环做同样的事。"""

import asyncio
import operator
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from openai import AsyncOpenAI

from agent_eval.agent import (
    MODEL,
    TOOLS,
    AgentConfig,
    AgentError,
    AgentResult,
    ToolStep,
    call_tool,
)


class State(TypedDict):
    """在各个节点之间传递的数据。operator.add 表示把新内容接在旧列表后面。"""

    messages: Annotated[list[Any], operator.add]
    steps: Annotated[list[ToolStep], operator.add]
    model_calls: int


async def run_graph_agent(
    client: AsyncOpenAI, db_path: Path, question: str, config: AgentConfig
) -> AgentResult:
    """按流程图运行：调用模型 → 执行工具 → 再调用模型，直到得出答案。"""
    tools = [tool for tool in TOOLS if tool["function"]["name"] in config.tools]

    async def call_model(state: State) -> dict[str, Any]:
        """节点：调用一次模型。"""
        response = await client.chat.completions.create(
            model=MODEL, messages=state["messages"], tools=tools
        )
        message = response.choices[0].message.model_dump(exclude_none=True)
        return {"messages": [message], "model_calls": state["model_calls"] + 1}

    async def run_tools(state: State) -> dict[str, Any]:
        """节点：执行模型要求的工具。"""
        messages: list[Any] = []
        steps: list[ToolStep] = []
        for tool_call in state["messages"][-1]["tool_calls"]:
            name = tool_call["function"]["name"]
            arguments = tool_call["function"]["arguments"]
            result = await asyncio.to_thread(call_tool, db_path, name, arguments)
            steps.append(ToolStep(name=name, arguments=arguments, result=result))
            messages.append(
                {"role": "tool", "tool_call_id": tool_call["id"], "content": result}
            )
        return {"messages": messages, "steps": steps}

    def after_model(state: State) -> str:
        """条件边：模型要用工具就去执行，否则结束。"""
        return "run_tools" if state["messages"][-1].get("tool_calls") else END

    def after_tools(state: State) -> str:
        """条件边：还有调用次数就继续问模型，否则结束。"""
        return "call_model" if state["model_calls"] < config.max_steps else END

    graph = StateGraph(State)
    graph.add_node("call_model", call_model)
    graph.add_node("run_tools", run_tools)
    graph.add_edge(START, "call_model")
    graph.add_conditional_edges("call_model", after_model, ["run_tools", END])
    graph.add_conditional_edges("run_tools", after_tools, ["call_model", END])

    final = await graph.compile().ainvoke(
        {
            "messages": [
                {"role": "system", "content": config.prompt},
                {"role": "user", "content": question},
            ],
            "steps": [],
            "model_calls": 0,
        },
        {"recursion_limit": config.max_steps * 2 + 1},
    )

    last = final["messages"][-1]
    if last["role"] == "tool":
        raise AgentError(
            f"调用模型 {config.max_steps} 次后仍未得出答案", final["steps"]
        )
    return AgentResult(answer=(last.get("content") or "").strip(), steps=final["steps"])
