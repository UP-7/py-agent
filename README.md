# Agent 离线评测平台

给 AI Agent “考试”的服务：批量提问、自动打分、分析错题原因，并对比两次成绩。

被测的是一个订单查询 Agent：用户用中文提问，它自己查看表结构、编写 SQL、查询数据库，再给出答案。同一个 Agent 有手写循环和 LangGraph 两种写法，可以用同一套题目对比。

## 功能

- **批量并发评测**：用信号量限制同时运行的题数，一道题超时或出错不影响其他题
- **自动打分**：文字相同或数值相等就算答对，如 `1500` 和 `1,500.00`
- **错题归因**：按规则推测原因，如格式不对、没有查询数据库、SQL 报错、调用次数用完
- **成绩保存**：每完成一道题就保存一次，可以随时查看进度
- **成绩对比**：对比两次评测，找出哪些题变好、哪些题变差
- **只读查询**：Agent 只能读取订单库，单次查询最多运行 5 秒、返回 50 行

技术栈：Python 3.12、FastAPI、Pydantic、SQLAlchemy、LangGraph、DeepSeek、PostgreSQL / SQLite、Docker Compose、uv、pytest

## 架构

```mermaid
flowchart LR
    user[用户] -->|提交评测| api[FastAPI 接口]
    user -->|命令行| evaluator
    api -->|后台运行| evaluator[评测器<br/>并发、超时、打分]
    evaluator --> runner{选择写法}
    runner --> handwritten[手写循环]
    runner --> langgraph[LangGraph]
    handwritten --> model[DeepSeek 模型]
    langgraph --> model
    handwritten --> tools[工具]
    langgraph --> tools
    tools --> orders[(订单库<br/>SQLite)]
    api --> runs[(成绩库<br/>SQLite / PostgreSQL)]
```

Agent 的工作过程：调用模型 → 模型要求使用工具就执行工具 → 把结果交给模型，如此循环，直到模型给出答案，或调用模型的次数达到上限（默认 8 次）。

## 启动

先复制配置文件，并在 `.env` 中填写 `DEEPSEEK_API_KEY`：

```bash
cp .env.example .env
```

### 方式一：本机运行

需要先安装 [uv](https://docs.astral.sh/uv/)。成绩保存在 `data/runs.db`。

```bash
uv sync
uv run uvicorn agent_eval.api:app --port 8000
```

打开 <http://127.0.0.1:8000/docs>，可以在网页上调用接口。

### 方式二：Docker Compose

还需要在 `.env` 中填写 `POSTGRES_PASSWORD`，可以用 `openssl rand -hex 16` 生成。成绩保存在 PostgreSQL 中，删除容器后仍然保留。

```bash
docker compose up -d --build
```

打开 <http://127.0.0.1:8001/docs>。停止服务用 `docker compose down`；加上 `-v` 会连同成绩一起删除。

## 使用

### 命令行

命令行只显示结果，不保存成绩；需要保存和对比时，请通过接口提交。

```bash
# 问一个问题，并显示每一步用了什么工具
uv run agent-ask "一共有多少个订单？"

# 运行全部题目
uv run agent-run cases/orders.jsonl

# 用 LangGraph 版只跑难题，同时运行 2 道
uv run agent-run cases/orders.jsonl --agent langgraph --difficulty hard --concurrency 2
```

### 接口

| 接口 | 作用 |
|---|---|
| `POST /runs` | 提交一次评测，立刻返回编号 |
| `GET /runs` | 查看最近的评测 |
| `GET /runs/{run_id}` | 查看一次评测的进度和每道题的结果 |
| `GET /compare?before=1&after=2` | 对比两次评测 |
| `GET /health` | 检查服务是否正常 |

```bash
curl -X POST http://127.0.0.1:8000/runs \
  -H "Content-Type: application/json" \
  -d '{"agent": "langgraph", "concurrency": 4}'
```

### 可选的 Agent

| 名称 | 说明 |
|---|---|
| `default` | 手写循环 |
| `langgraph` | LangGraph 版，提示词、工具和次数上限与 `default` 相同 |
| `no-format` | 故意变弱：提示词不要求答案格式 |
| `few-steps` | 故意变弱：只能执行 SQL，最多调用 3 次模型 |

后两种用来产生错题，检验错题归因和成绩对比是否有效。

## 手写循环和 LangGraph 对比

两个版本使用相同的模型、提示词和工具，各跑 5 遍 13 道题：

| | 手写循环 | LangGraph |
|---|---|---|
| 答对 | 64/65 | 65/65 |
| 平均每题耗时 | 2.28 秒 | 2.29 秒 |
| 平均每题调用工具 | 2.91 次 | 3.06 次 |
| 框架开销（不含模型） | 0.21 毫秒/题 | 1.86 毫秒/题 |
| 代码量 | 34 行（循环函数） | 90 行（整个文件） |
| 项目依赖 | 36 个包 | 58 个包 |
| Docker 镜像 | 386 MB | 466 MB |

- **准确率和速度没有明显差别**：只差 1 道题，属于正常波动；时间几乎都花在等待模型上。
- **这个项目用手写循环就够了**：流程简单，手写的代码更少，依赖也更少。
- **流程变复杂时再考虑 LangGraph**：例如需要人工审批、断点恢复，或多个 Agent 分工。

## 题目

题目在 `cases/orders.jsonl` 中，每行一道，共 13 道（简单 2、中等 5、困难 6）：

```json
{"id": "sum-paid", "question": "已支付订单的总金额是多少元？", "expected": "7720", "difficulty": "medium", "tags": ["sum", "filter"]}
```

订单库是示例数据，首次运行时自动生成。标准答案在测试中用 SQL 核对过。

## 测试

```bash
uv run pytest
```

测试使用模拟的模型，不需要 Key，也不产生费用。

## 代码结构

```text
src/agent_eval/
├── api.py          # FastAPI 接口
├── run.py          # 命令行：批量评测
├── ask.py          # 命令行：单次提问
├── evaluator.py    # 并发运行和打分
├── failure.py      # 错题归因
├── compare.py      # 对比两次评测
├── runner.py       # 选择手写版或 LangGraph 版
├── agent.py        # 手写版 Agent、工具和各种设置
├── graph_agent.py  # LangGraph 版 Agent
├── storage.py      # 保存成绩
├── database.py     # 创建和只读查询订单库
├── sample_data.py  # 示例订单数据
├── loader.py       # 读取并校验题目
├── models.py       # 题目的数据格式
└── config.py       # 读取配置
```

## 目前的局限

- 题目只有 13 道，成绩只能说明在这套题上的表现
- 错题归因使用简单规则，结论不一定准确
- 评测在服务进程内运行，服务重启后，没跑完的评测会标记为中断，需要重新提交
- 接口没有登录验证，只适合在本机使用
