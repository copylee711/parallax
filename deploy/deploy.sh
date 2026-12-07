#!/usr/bin/env bash
# 把当前提交零停机部署到 xa（蓝绿切换）。只部署已提交的内容（git archive），工作区未提交的改动不会被带上。
# 原理：在 18082 起临时新实例 parallax-green → 健康检查通过后用 iptables 把 agent-tunnel 流量原子切到 18082
#       → 等待旧 parallax-app-1 排空后重建 18080 → 健康检查通过后移除 iptables 规则切回 18080 → 排空并清理 parallax-green。
# 用法：bash deploy/deploy.sh [git-ref]
set -euo pipefail
REF="${1:-HEAD}"
HOST="${DEPLOY_HOST:-xa}"
REV=$(git rev-parse --short "$REF")
echo "零停机部署 $REV 到 $HOST"
git archive --format=tar "$REF" | ssh "$HOST" "set -e; rm -rf /opt/parallax/src.new; mkdir -p /opt/parallax/src.new /opt/parallax/data; tar -x -C /opt/parallax/src.new; chown 1000:1000 /opt/parallax/data; rm -rf /opt/parallax/src.prev; [ -d /opt/parallax/src ] && mv /opt/parallax/src /opt/parallax/src.prev; mv /opt/parallax/src.new /opt/parallax/src; echo $REV > /opt/parallax/src/REVISION"

ssh "$HOST" bash -s -- "$REV" <<'REMOTE'
set -euo pipefail
REV="$1"
GREEN_PORT=18082
BLUE_PORT=18080
TUNNEL_UID=$(id -u agent-tunnel)
LOCK="/opt/parallax/data/.deploying"

wait_healthy() {
  local port="$1"
  for _ in $(seq 1 40); do
    if curl -fsS "http://127.0.0.1:${port}/healthz" >/dev/null 2>&1 \
       && curl -fsS "http://127.0.0.1:${port}/api/status" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 1
}

wait_drain() {
  local port="$1"
  for _ in $(seq 1 90); do
    local body
    body=$(curl -fsS "http://127.0.0.1:${port}/healthz" 2>/dev/null || echo '{"active":0}')
    local active
    active=$(echo "$body" | sed -n 's/.*"active"[[:space:]]*:[[:space:]]*\([0-9]*\).*/\1/p')
    [ "${active:-0}" = "0" ] && break
    sleep 1
  done
}

remove_rule() {
  while iptables -t nat -C OUTPUT -d 127.0.0.1 -p tcp --dport "$BLUE_PORT" \
      -m owner --uid-owner "$TUNNEL_UID" -m comment --comment parallax-green \
      -j REDIRECT --to-ports "$GREEN_PORT" 2>/dev/null; do
    iptables -t nat -D OUTPUT -d 127.0.0.1 -p tcp --dport "$BLUE_PORT" \
      -m owner --uid-owner "$TUNNEL_UID" -m comment --comment parallax-green \
      -j REDIRECT --to-ports "$GREEN_PORT"
  done
}

cleanup_fail() {
  rm -f "$LOCK"
  # 仅当 18080 已经健康时才移除规则；否则保留 green 继续兜底
  if curl -fsS "http://127.0.0.1:${BLUE_PORT}/healthz" >/dev/null 2>&1; then
    remove_rule
    docker rm -f parallax-green >/dev/null 2>&1 || true
  fi
}
trap cleanup_fail ERR

cd /opt/parallax/src
docker build --network host \
  --build-arg HTTP_PROXY=http://127.0.0.1:7890 \
  --build-arg HTTPS_PROXY=http://127.0.0.1:7890 \
  -f deploy/Dockerfile -t parallax:latest .
docker tag parallax:latest "parallax:${REV}"

# 标记正在蓝绿切换，防止新实例启动时把旧实例仍在跑的分析标为 failed
touch "$LOCK"
remove_rule
docker rm -f parallax-green >/dev/null 2>&1 || true

# 1) 启动临时绿色实例（18082，不跑定时热榜、不执行 recover）
docker run -d --name parallax-green --network host \
  --env-file /opt/parallax/.env \
  -e PARALLAX_PORT="$GREEN_PORT" \
  -e PARALLAX_SKIP_RECOVER=1 \
  -e PARALLAX_HOT_HOURS="" \
  -v /opt/parallax/data:/data \
  parallax:latest >/dev/null

echo "等待 green(${GREEN_PORT}) 就绪..."
wait_healthy "$GREEN_PORT"

# 2) 原子切流量：agent-tunnel 发起的新连接立即转到 18082（0ms 停机）；root 检查仍直连 18080
iptables -t nat -I OUTPUT -d 127.0.0.1 -p tcp --dport "$BLUE_PORT" \
  -m owner --uid-owner "$TUNNEL_UID" -m comment --comment parallax-green \
  -j REDIRECT --to-ports "$GREEN_PORT"
echo "流量已切到 green(${GREEN_PORT})，排空旧实例..."

# 3) 排空旧实例并重建主容器 parallax-app-1（18080）
wait_drain "$BLUE_PORT"
sleep 3
cd /opt/parallax/src/deploy
docker compose -p parallax up -d --force-recreate
echo "等待新主实例(${BLUE_PORT}) 就绪..."
wait_healthy "$BLUE_PORT"

# 4) 原子切回主实例 18080，并排空清理 green
remove_rule
echo "流量已切回主实例(${BLUE_PORT})，排空并清理 green..."
wait_drain "$GREEN_PORT"
sleep 5
docker rm -f parallax-green >/dev/null 2>&1 || true
rm -f "$LOCK"

curl -fsS "http://127.0.0.1:${BLUE_PORT}/api/status"
REMOTE
echo
echo "零停机部署完成：$REV。回退：ssh $HOST 'docker tag parallax:<旧版本> parallax:latest && cd /opt/parallax/src/deploy && docker compose -p parallax up -d'"
