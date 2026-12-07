# 构建上下文为仓库根目录：docker build -f deploy/Dockerfile .
FROM node:24.21.0-bookworm-slim AS web
ENV NO_PROXY=registry.npmmirror.com,cdn.npmmirror.com no_proxy=registry.npmmirror.com,cdn.npmmirror.com
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
# 国内镜像直连；npm 默认会把锁文件里的 npmjs 地址替换成这里的 registry，integrity 照常校验
RUN npm ci --no-audit --no-fund --registry=https://registry.npmmirror.com
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ARG HTTP_PROXY
ARG HTTPS_PROXY
# xa 经代理访问 PyPI 会超时，Python 依赖改走国内镜像直连。
# 锁文件里记的是 files.pythonhosted.org 的绝对地址，所以先导出带哈希的清单再从镜像装：
# 镜像上的文件与 PyPI 相同，哈希校验照常生效。
ARG PYPI_MIRROR=https://mirrors.aliyun.com/pypi/simple/
ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1     NO_PROXY=mirrors.aliyun.com no_proxy=mirrors.aliyun.com
RUN pip install --no-cache-dir -i "$PYPI_MIRROR" uv==0.10.4
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project -o /tmp/req.txt  && uv venv .venv  && uv pip install --python .venv/bin/python --index-url "$PYPI_MIRROR" --require-hashes -r /tmp/req.txt
COPY backend/app ./app
COPY --from=web /web/dist /app/frontend/dist
RUN useradd -u 1000 -m app && mkdir -p /data && chown app /data
USER app
ENV PARALLAX_DB=/data/parallax.db HTTP_PROXY= HTTPS_PROXY=
CMD ["sh", "-c", "exec /app/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port \"${PARALLAX_PORT:-18080}\" --proxy-headers --forwarded-allow-ips 127.0.0.1"]
