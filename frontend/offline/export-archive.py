"""导出线上存档的静态数据（赛后下线时用，见 AGENTS.md「下线与恢复」）。

先用备份库在本机起一个只读后端（密钥全部换成占位，关掉热榜定时和恢复），再运行：
    backend/.venv/Scripts/python.exe frontend/offline/export-archive.py --db 备份库 --api http://127.0.0.1:8765
产物写到 frontend/archive-data/（不进仓库），和 npm run build:archive 的 dist-archive/ 一起部署。
所有数据都经本机接口或直接读库得到，不调用任何外部服务。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "archive-data"


def get(api: str, path: str, raw: bool = False):
    with urllib.request.urlopen(api + path, timeout=60) as r:
        body = r.read().decode("utf-8")
    if raw:
        return body
    b = json.loads(body)
    if not b.get("ok"):
        raise RuntimeError(f"{path}: {b.get('error')}")
    return b["data"]


def bj_day(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime((ts or 0) + 8 * 3600))


def cache(db: sqlite3.Connection, key: str):
    row = db.execute("SELECT response_json FROM http_cache WHERE key=?", (key,)).fetchone()
    if not row:
        return None
    try:
        return json.loads(row[0])
    except (TypeError, ValueError):
        return None


def write(rel: str, data) -> int:
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    p.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--api", default="http://127.0.0.1:8765")
    args = ap.parse_args()
    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row

    # 同一个问题跑过多次时只留最新一次（按 norm_title 去重，和线上统计口径一致）
    rows = db.execute("SELECT id, question, norm_title, source, created_at, result_json FROM topics"
                      " WHERE status='done' AND result_json IS NOT NULL ORDER BY created_at DESC").fetchall()
    index, seen, total = [], set(), 0
    for r in rows:
        key = r["norm_title"] or r["question"]
        if key in seen:
            continue
        seen.add(key)
        result = json.loads(r["result_json"])
        meta = cache(db, f"hot_meta:{r['id']}") or {}
        index.append({"topic_id": r["id"], "question": r["question"], "source": r["source"],
                      "summary": result.get("summary"), "route": result.get("route"),
                      "day": meta.get("day") or bj_day(r["created_at"]), "thumbnail": meta.get("thumbnail", "")})
        total += write(f"topics/{r['id']}.json", get(args.api, f"/api/topics/{r['id']}"))
        total += write(f"streams/{r['id']}.txt", get(args.api, f"/api/topics/{r['id']}/stream?cursor=0", raw=True))
    print("议题", len(index))

    # 首页按问题查快答时用最新一次；每次快答都导出文件，比赛期间分享出去的旧链接 /q/{id} 也能打开
    quick, zhida, n = {}, 0, 0
    for r in db.execute("SELECT id, question FROM quick_answers WHERE status='done' ORDER BY created_at DESC"):
        quick.setdefault(r["question"], r["id"])
        n += 1
        total += write(f"quick/{r['id']}.json", get(args.api, f"/api/quick/{r['id']}"))
        z = cache(db, f"zhida:{r['id']}")
        if z:
            total += write(f"zhida/{r['id']}.json", z)
            zhida += 1
    print("快答", n, "条，", len(quick), "个不同问题，其中带对照直答", zhida)

    hot = get(args.api, "/api/hot")
    curated = get(args.api, "/api/curated")
    total += write("index.json", {"built_at": time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() + 8 * 3600)),
                                  "topics": index, "quick": quick, "hot": hot, "curated": curated})
    print(f"共 {total / 1e6:.1f} MB → {OUT}")


if __name__ == "__main__":
    main()
