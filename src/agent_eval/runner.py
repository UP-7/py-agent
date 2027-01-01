from pathlib import Path

from openai import AsyncOpenAI

from agent_eval.agent import AgentConfig, AgentResult, run_agent
from agent_eval.graph_agent import run_graph_agent


async def answer_question(
    client: AsyncOpenAI, db_path: Path, question: str, config: AgentConfig
) -> AgentResult:
    """根据设置，选择用手写版还是 LangGraph 版来回答问题。"""
    if config.framework == "langgraph":
        return await run_graph_agent(client, db_path, question, config)
    return await run_agent(client, db_path, question, config)
