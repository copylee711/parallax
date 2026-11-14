# 构建上下文为仓库根目录：docker build -f deploy/Dockerfile .
FROM node:24.21.0-bookworm-slim AS web
ARG HTTP_PROXY
ARG HTTPS_PROXY
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ARG HTTP_PROXY
ARG HTTPS_PROXY
ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
RUN pip install --no-cache-dir uv==0.10.4
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/app ./app
COPY --from=web /web/dist /app/frontend/dist
RUN useradd -u 1000 -m app && mkdir -p /data && chown app /data
USER app
ENV CHENGLING_DB=/data/chengling.db HTTP_PROXY= HTTPS_PROXY=
CMD ["/app/backend/.venv/bin/uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18080", \
     "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1"]
