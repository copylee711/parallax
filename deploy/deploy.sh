#!/usr/bin/env bash
# 把当前提交部署到 xa。只部署已提交的内容（git archive），工作区未提交的改动不会被带上。
# 用法：bash deploy/deploy.sh [git-ref]
set -euo pipefail
REF="${1:-HEAD}"
HOST="${DEPLOY_HOST:-xa}"
REV=$(git rev-parse --short "$REF")
echo "部署 $REV 到 $HOST"
git archive --format=tar "$REF" | ssh "$HOST" "set -e; rm -rf /opt/chengling/src.new; mkdir -p /opt/chengling/src.new /opt/chengling/data; tar -x -C /opt/chengling/src.new; chown 1000:1000 /opt/chengling/data; rm -rf /opt/chengling/src.prev; [ -d /opt/chengling/src ] && mv /opt/chengling/src /opt/chengling/src.prev; mv /opt/chengling/src.new /opt/chengling/src; echo $REV > /opt/chengling/src/REVISION"
ssh "$HOST" "set -e; cd /opt/chengling/src; docker build --network host --build-arg HTTP_PROXY=http://127.0.0.1:7890 --build-arg HTTPS_PROXY=http://127.0.0.1:7890 -f deploy/Dockerfile -t chengling:latest . ; cd deploy; docker tag chengling:latest chengling:$REV; docker compose -p chengling up -d; for i in \$(seq 1 30); do curl -fsS http://127.0.0.1:18080/healthz >/dev/null 2>&1 && break; sleep 1; done; curl -fsS http://127.0.0.1:18080/api/status"
echo
echo "完成：$REV。回退：ssh $HOST 'docker tag chengling:<旧版本> chengling:latest && cd /opt/chengling/src/deploy && docker compose -p chengling up -d'"
