# 从官方的精简版 Python 3.12 开始
FROM python:3.12-slim

# 放入 uv，版本和本机一致
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
ENV UV_NO_CACHE=1 UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never

# 后面的操作都在 /app 文件夹里进行
WORKDIR /app

# 先只装依赖：只要这两个文件没变，下次打包就直接用缓存
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# 再放入代码和题目，并安装项目本身
COPY README.md ./
COPY src ./src
COPY cases ./cases
RUN uv sync --locked --no-dev

# 用普通用户运行，不用权限最大的 root
RUN useradd --create-home app && mkdir data && chown app:app data
USER app

# 容器启动时执行的命令。0.0.0.0 表示允许从容器外面访问
EXPOSE 8000
CMD [".venv/bin/uvicorn", "agent_eval.api:app", "--host", "0.0.0.0", "--port", "8000"]
