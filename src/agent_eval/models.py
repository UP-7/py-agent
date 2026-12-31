from typing import Literal

from pydantic import BaseModel, Field


class EvalCase(BaseModel):
    """一条评测用例：问 Agent 什么，以及期望得到什么答案。"""

    id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    expected: str
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    tags: list[str] = Field(default_factory=list)
