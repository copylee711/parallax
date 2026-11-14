"""PROTOTYPE — 用完即删。

为 RidgeMap 视觉原型造数据：从本地库里已检索的议题读回答，用大模型抽命题、判立场，
算出阵营与共识/分歧，写到 frontend/src/prototype/ridgemap/data.json。
这不是 M1 流水线：没有双判官、没有规范化、没有校验，只为看图。

运行：cd backend && uv run python prototype_ridgemap_data.py
"""
import asyncio
import json
import math
import random
import sys
from pathlib import Path

from app.config import load_settings
from app.services import Services
from app.pipeline.retrieve import topic_id_for

TOPIC = "程序员35岁危机是真的吗"
OUT = Path(__file__).resolve().parent.parent / "frontend/src/prototype/ridgemap/data.json"

PROP_PROMPT = """下面是知乎上关于「{topic}」的 {n} 个回答摘要。请归纳出 14 条可被支持或反对的命题，
要求：覆盖双方的主要论点，也包括可能双方都认的说法；每条是一句完整、具体的陈述（不超过 30 字）；
type 取 fact（事实）、value（价值取舍）、definition（概念界定）、prediction（预测）之一。
只输出 JSON：{{"propositions":[{{"id":"p1","text":"...","type":"fact"}}]}}

{answers}"""

STANCE_PROMPT = """议题：「{topic}」。命题列表：
{props}

对下面每个回答，判断它对每条命题的立场：s=支持，o=反对，n=没表态。只依据回答原文，不要推测。
只输出 JSON：{{"stances":{{"回答id":{{"p1":"s","p2":"n"}}}}}}

{answers}"""


def summary(row, limit=360):
    texts = json.loads(row["texts_json"])
    return " ".join(texts)[:limit].replace("\n", " ")


def kmeans2(vecs, iters=30):
    """两类 k-means（纯 Python，原型够用）。"""
    random.seed(7)
    c = random.sample(vecs, 2)
    lab = [0] * len(vecs)
    for _ in range(iters):
        lab = [min((0, 1), key=lambda k: sum((a - b) ** 2 for a, b in zip(v, c[k]))) for v in vecs]
        for k in (0, 1):
            mem = [v for v, l in zip(vecs, lab) if l == k]
            if mem:
                c[k] = [sum(x) / len(mem) for x in zip(*mem)]
    return lab, c


def pc1(vecs):
    """第一主成分（幂迭代）。"""
    d = len(vecs[0])
    mean = [sum(x) / len(vecs) for x in zip(*vecs)]
    X = [[a - m for a, m in zip(v, mean)] for v in vecs]
    w = [1.0] * d
    for _ in range(100):
        s = [sum(xi * wi for xi, wi in zip(x, w)) for x in X]
        w = [sum(s[i] * X[i][j] for i in range(len(X))) for j in range(d)]
        n = math.sqrt(sum(a * a for a in w)) or 1
        w = [a / n for a in w]
    return [sum(xi * wi for xi, wi in zip(x, w)) for x in X]


async def main():
    s = Services.create(load_settings())
    try:
        tid = topic_id_for(TOPIC)
        rows = s.db.query("SELECT * FROM answers WHERE topic_id=? ORDER BY votes DESC", (tid,))
        print(f"{len(rows)} answers", file=sys.stderr)
        listing = "\n".join(f"[{r['content_id']}] {summary(r, 220)}" for r in rows)
        props = (await s.llm.chat_json(PROP_PROMPT.format(topic=TOPIC, n=len(rows), answers=listing),
                                       purpose="proto_props", max_tokens=3000))["propositions"]
        print(f"{len(props)} propositions", file=sys.stderr)
        plist = "\n".join(f"{p['id']}: {p['text']}" for p in props)

        async def judge(batch):
            ans = "\n\n".join(f"[{r['content_id']}] {summary(r)}" for r in batch)
            out = await s.llm.chat_json(STANCE_PROMPT.format(topic=TOPIC, props=plist, answers=ans),
                                        purpose="proto_stance", max_tokens=4000)
            return out["stances"]

        batches = [rows[i:i + 10] for i in range(0, len(rows), 10)]
        stances = {}
        for part in await asyncio.gather(*(judge(b) for b in batches)):
            stances.update(part)

        pids = [p["id"] for p in props]
        val = {"s": 1, "o": -1}
        keep = [r for r in rows if any(stances.get(r["content_id"], {}).get(p) in val for p in pids)]
        vecs = [[val.get(stances[r["content_id"]].get(p), 0) for p in pids] for r in keep]
        lab, cent = kmeans2(vecs)
        # 稀疏向量上 k-means 与第一主成分不一致，改为沿两个阵营中心的连线投影，横轴与阵营一致
        axis = [b - a for a, b in zip(cent[0], cent[1])]
        xs = [sum(v * w for v, w in zip(vec, axis)) for vec in vecs]
        lo, hi = min(xs), max(xs)
        xs = [(x - lo) / (hi - lo or 1) for x in xs]
        left = 0
        camps = ["L" if l == left else "R" for l in lab]

        answers = []
        for r, x, c in zip(keep, xs, camps):
            answers.append({
                "id": r["content_id"], "title": r["title"], "url": r["url"], "author": r["author"],
                "badge": r["badge"], "votes": r["votes"], "created_at": r["created_at"], "band": r["band"],
                "excerpt": summary(r, 140), "x": round(x, 4), "camp": c,
                "stances": {p: stances[r["content_id"]].get(p, "n") for p in pids},
            })
        nL, nR = camps.count("L"), camps.count("R")
        out_props = []
        for p in props:
            st = {}
            for camp, n in (("L", nL), ("R", nR)):
                sel = [a["stances"][p["id"]] for a in answers if a["camp"] == camp]
                st[camp] = {"s": sel.count("s"), "o": sel.count("o"), "n": n}
            net = {k: (v["s"] - v["o"]) / max(1, v["n"]) for k, v in st.items()}
            support = {k: v["s"] / max(1, v["n"]) for k, v in st.items()}
            bridging = min(support.values())
            divisive = abs(net["L"] - net["R"])
            out_props.append({**p, "stats": st, "net": net, "bridging": round(bridging, 3),
                              "divisiveness": round(divisive, 3),
                              "mentions": sum(1 for a in answers if a["stances"][p["id"]] != "n")})
        # 粗分：桥接分高 → 共识；分裂度高 → 分歧
        for p in out_props:
            p["kind"] = ("consensus" if p["bridging"] >= 0.2 and p["divisiveness"] < 0.3
                         else "crux" if p["divisiveness"] >= 0.3 else "other")
        data = {"topic": TOPIC, "camps": {"L": nL, "R": nR}, "propositions": out_props, "answers": answers}
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        for p in sorted(out_props, key=lambda p: p["kind"]):
            print(p["kind"], p["type"], p["bridging"], p["divisiveness"], p["mentions"], p["text"])
        print(f"camps L={nL} R={nR}; wrote {OUT}")
    finally:
        await s.aclose()


asyncio.run(main())
