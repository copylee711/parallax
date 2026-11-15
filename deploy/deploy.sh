#!/usr/bin/env bash
# 把当前提交部署到 xa。只部署已提交的内容（git archive），工作区未提交的改动不会被带上。
# 用法：bash deploy/deploy.sh [git-ref]
set -euo pipefail
REF="${1:-HEAD}"
HOST="${DEPLOY_HOST:-xa}"
REV=$(git rev-parse --short "$REF")
echo "部署 $REV 到 $HOST"
git archive --format=tar "$REF" | ssh "$HOST" "set -e; rm -rf /opt/parallax/src.new; mkdir -p /opt/parallax/src.new /opt/parallax/data; tar -x -C /opt/parallax/src.new; chown 1000:1000 /opt/parallax/data; rm -rf /opt/parallax/src.prev; [ -d /opt/parallax/src ] && mv /opt/parallax/src /opt/parallax/src.prev; mv /opt/parallax/src.new /opt/parallax/src; echo $REV > /opt/parallax/src/REVISION"
ssh "$HOST" "set -e; cd /opt/parallax/src; docker build --network host --build-arg HTTP_PROXY=http://127.0.0.1:7890 --build-arg HTTPS_PROXY=http://127.0.0.1:7890 -f deploy/Dockerfile -t parallax:latest . ; cd deploy; docker tag parallax:latest parallax:$REV; docker compose -p parallax up -d; for i in \$(seq 1 30); do curl -fsS http://127.0.0.1:18080/healthz >/dev/null 2>&1 && break; sleep 1; done; curl -fsS http://127.0.0.1:18080/api/status"
echo
echo "完成：$REV。回退：ssh $HOST 'docker tag parallax:<旧版本> parallax:latest && cd /opt/parallax/src/deploy && docker compose -p parallax up -d'"
