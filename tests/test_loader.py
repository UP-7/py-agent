from pathlib import Path

import pytest

from agent_eval.loader import CaseLoadError, load_cases


def test_load_valid_cases(tmp_path: Path) -> None:
    file = tmp_path / "cases.jsonl"
    file.write_text(
        '{"id": "a", "question": "问题一", "expected": "1"}\n'
        "\n"
        '{"id": "b", "question": "问题二", "expected": "2", "difficulty": "hard"}\n',
        encoding="utf-8",
    )

    cases = load_cases(file)

    assert [case.id for case in cases] == ["a", "b"]
    assert cases[0].difficulty == "easy"
    assert cases[1].difficulty == "hard"


@pytest.mark.parametrize(
    "bad_line",
    [
        '{"id": "b", "question": "缺少 expected"}',
        '{"id": "b", "question": "难度非法", "expected": "1", "difficulty": "unknown"}',
        "这不是 JSON",
    ],
)
def test_invalid_line_reports_line_number(tmp_path: Path, bad_line: str) -> None:
    file = tmp_path / "cases.jsonl"
    file.write_text(
        '{"id": "a", "question": "正常", "expected": "1"}\n' + bad_line + "\n",
        encoding="utf-8",
    )

    with pytest.raises(CaseLoadError, match="第 2 行"):
        load_cases(file)


def test_duplicate_id_reports_line_number(tmp_path: Path) -> None:
    file = tmp_path / "cases.jsonl"
    file.write_text(
        '{"id": "hyq", "question": "重复", "expected": "2"}\n'
        "\n"
        '{"id": "hyq", "question": "重复么", "expected": "1"}\n',  # 写两行 id 相同的合法用例，每行末尾加 \n
        encoding="utf-8",
    )

    with pytest.raises(CaseLoadError, match="第 3 行"):  # 期望错误信息里包含什么？
        load_cases(file)
