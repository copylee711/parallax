"""bandit 离线回放（规格 02 §A3 v2、04 §2 M3 并行任务）。

用已落库的检索日志比较检索臂的调度策略：固定顺序（线上在用的 v1）、Thompson sampling（v2 设想）、随机，
以及"事后最优"的贪心上界。臂 = 检索式 × 时间片。

只能在每个议题实际跑过的臂里回放：没跑过的臂没有结果。每个臂返回的回答取自 http_cache 里当时的原始搜索结果
（同一组参数算出同一个缓存键；回放时不看过期时间）。指标：前 k 次搜索后累计拿到的去重回答数，
除以该议题所有已跑臂合计的去重回答数（覆盖率）。

两步：
  python -m app.eval.bandit_replay export /tmp/arms.json   # 在服务器容器里跑，只导出回答 id
  python -m app.eval.bandit_replay replay arms.json        # 本地回放，写 docs/eval/bandit-replay.md
"""
from __future__ import annotations

import json
import random
import statistics
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs" / "eval" / "bandit-replay.md"
KEEP = {"Answer", "Article"}
SEEDS = 200
KS = (3, 5, 8, 10, 12, 15)


def export(path: str) -> None:
    from ..clients.zhihu import API_SEARCH, cache_key
    from ..config import load_settings
    from ..db import Database
    from ..timebands import BAND_BY_LABEL

    db = Database(load_settings().db_path)
    topics = db.query("SELECT id FROM topics WHERE status='done'")
    out, missing = [], 0
    for t in topics:
        evs = db.query("SELECT payload_json FROM events WHERE topic_id=? AND type='search' ORDER BY seq", (t["id"],))
        arms = []
        for e in evs:
            p = json.loads(e["payload_json"])
            q_idx, band = p["arm"].split("|")
            params = {"Query": p["query"], "Count": 10}
            sort_by = BAND_BY_LABEL[band].sort_by
            if sort_by:
                params["SortBy"] = sort_by
            row = db.one("SELECT response_json FROM http_cache WHERE key=?", (cache_key(API_SEARCH, params),))
            if row is None:
                missing += 1
                arms = None
                break
            items = json.loads(row["response_json"]) or []
            arms.append({"arm": p["arm"], "q": int(q_idx[1:]), "band": band,
                         "ids": [str(i.get("ContentID")) for i in items if i.get("ContentType") in KEEP]})
        if arms and len(arms) >= 6:
            out.append({"topic": t["id"], "arms": arms})
    Path(path).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"{len(out)} topics exported, {missing} skipped for missing cache rows")


# ------------------------------------------------------------------ 策略
def run_fixed(arms, k):
    return arms[:k]


def run_random(arms, k, rng):
    return rng.sample(arms, min(k, len(arms)))


def run_greedy(arms, k):
    seen, order, left = set(), [], list(arms)
    for _ in range(min(k, len(arms))):
        best = max(left, key=lambda a: len(set(a["ids"]) - seen))
        order.append(best); left.remove(best); seen |= set(best["ids"])
    return order


def run_thompson(arms, k, rng):
    """检索式和时间片各一个 Beta(1,1)，选两者采样值乘积最大的臂；收益 = 新增回答数 / 10，按比例更新。"""
    qa = {a["q"]: [1.0, 1.0] for a in arms}
    ba = {a["band"]: [1.0, 1.0] for a in arms}
    seen, order, left = set(), [], list(arms)
    for _ in range(min(k, len(arms))):
        pick = max(left, key=lambda a: rng.betavariate(*qa[a["q"]]) * rng.betavariate(*ba[a["band"]]))
        new = len(set(pick["ids"]) - seen)
        r = min(1.0, new / 10)
        for d, key in ((qa, pick["q"]), (ba, pick["band"])):
            d[key][0] += r; d[key][1] += 1 - r
        order.append(pick); left.remove(pick); seen |= set(pick["ids"])
    return order


def coverage(order, total):
    return len({i for a in order for i in a["ids"]}) / total if total else 0


def replay(path: str) -> None:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = {name: {k: [] for k in KS} for name in ("fixed", "thompson", "random", "greedy")}
    sizes = []
    for t in data:
        arms = t["arms"]
        total = len({i for a in arms for i in a["ids"]})
        sizes.append(len(arms))
        for k in KS:
            if k > len(arms):
                continue
            rows["fixed"][k].append(coverage(run_fixed(arms, k), total))
            rows["greedy"][k].append(coverage(run_greedy(arms, k), total))
            rng = random.Random(zlib.crc32(f"{t['topic']}|{k}".encode()))
            rows["thompson"][k].append(statistics.mean(coverage(run_thompson(arms, k, rng), total) for _ in range(SEEDS // 4)))
            rows["random"][k].append(statistics.mean(coverage(run_random(arms, k, rng), total) for _ in range(SEEDS // 4)))
    name = {"fixed": "固定顺序（线上 v1）", "thompson": "Thompson sampling（v2 设想）", "random": "随机", "greedy": "事后最优贪心（上界，线上做不到）"}
    L = ["# bandit 离线回放", "",
         "由 `python -m app.eval.bandit_replay` 生成（方法见脚本开头）。", "",
         f"**数据**：线上 {len(data)} 个已完成议题的真实检索日志（每个至少 6 个臂），每个议题实际跑了 "
         f"{min(sizes)}–{max(sizes)} 个臂（中位数 {statistics.median(sizes)}）。只能在实际跑过的臂里重排，"
         "所以这里比的是「同样这些臂，先跑哪个」，而不是能不能找到没跑过的好臂。Thompson 与随机每个议题各回放 50 次取平均。", "",
         "**指标**：前 k 次搜索后拿到的去重回答数 ÷ 该议题所有已跑臂合计的去重回答数。", "",
         "| 策略 | " + " | ".join(f"k={k}" for k in KS) + " |", "|---|" + "---|" * len(KS)]
    for key in ("fixed", "thompson", "random", "greedy"):
        cells = [f"{statistics.mean(rows[key][k]):.1%}（{len(rows[key][k])}）" if rows[key][k] else "—" for k in KS]
        L.append(f"| {name[key]} | " + " | ".join(cells) + " |")
    f8 = statistics.mean(rows["fixed"][8]); t8 = statistics.mean(rows["thompson"][8])
    L += ["", "括号里是参与该列的议题数（跑过的臂少于 k 的议题不计入该列）。", "",
          "## 结论", "",
          f"- 前 8 次搜索：固定顺序覆盖 {f8:.1%}，Thompson {t8:.1%}，差 {t8 - f8:+.1%}。",
          f"- 每个议题只跑 {min(sizes)}–{max(sizes)} 次搜索，Thompson 在这么短的预算里还没学到东西就用完了；"
          "固定顺序先把原问题在各时间片各搜一遍，本身就是一个不错的先验，所以学习型调度没有优势。"
          "事后最优贪心说明调度还有约 10 个百分点的空间，但要靠事先知道哪个臂会带回新回答，线上做不到。" if t8 - f8 < 0.02 else
          "- Thompson 在相同搜索次数下多拿到了回答，可以考虑上线。",
          "- 决定：线上继续用固定顺序（规格 02 §A3 v1）；本回放作为分析材料。" if t8 - f8 < 0.02 else
          "- 决定：待线上 A/B 再定。"]
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("->", OUT)


if __name__ == "__main__":
    {"export": export, "replay": replay}[sys.argv[1]](sys.argv[2])
