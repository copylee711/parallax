"""你站哪边（规格 03 §6、01 §3）：用户对几条命题表态，和星图里每个回答比一比，看落在哪个阵营附近。

只用已经算好的结果（回答的 stances、阵营），不调用任何模型。
"""
from __future__ import annotations

VALUE = {"support": 1, "oppose": -1}
MIN_ITEMS, MAX_ITEMS = 2, 8


def questions(result: dict, limit: int = 5) -> list[str]:
    """出题：分歧里的命题按顺序取，最多 limit 条；不足 3 条用表态人数最多的命题补齐。"""
    props = {p["id"]: p for p in result.get("propositions") or []}
    out = [c["proposition"] for c in result.get("cruxes") or [] if c.get("proposition") in props][:limit]
    if len(out) < 3:
        rest = sorted((p for p in props.values() if p["id"] not in out),
                      key=lambda p: -(int(p.get("support") or 0) + int(p.get("oppose") or 0)))
        out += [p["id"] for p in rest if int(p.get("support") or 0) + int(p.get("oppose") or 0) > 0][:3 - len(out)]
    return out


def clean(raw) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if v in ("support", "oppose", "unsure")}


def score(result: dict, picks: dict[str, str]) -> dict:
    """返回 camp、各阵营接近度、同向比例、与你同向的回答 id、另一面的 2 条回答。"""
    mine = {pid: VALUE[v] for pid, v in picks.items() if v in VALUE}
    camps = result.get("camps") or []
    per_answer: dict[str, float] = {}
    opposite: dict[str, int] = {}
    for a in result.get("answers") or []:
        st = a.get("stances") or {}
        both = [pid for pid in mine if st.get(pid) in (1, -1)]
        if not both:
            continue
        same = sum(1 for pid in both if st[pid] == mine[pid])
        per_answer[a["id"]] = same / len(both)
        opposite[a["id"]] = len(both) - same
    by_camp = []
    answers = {a["id"]: a for a in result.get("answers") or []}
    for c in camps:
        vals = [v for aid, v in per_answer.items() if answers[aid].get("camp") == c["id"]]
        by_camp.append({"id": c["id"], "label": c.get("label") or c["id"],
                        "closeness": round(sum(vals) / len(vals), 3) if vals else None})
    ranked = sorted((c for c in by_camp if c["closeness"] is not None), key=lambda c: -c["closeness"])
    camp = ranked[0]["id"] if ranked else None
    agreeing = [aid for aid, v in per_answer.items() if v > 0.5]
    far = ranked[-1]["id"] if len(ranked) > 1 else None
    pool = [a for a in answers.values() if far and a.get("camp") == far and a.get("excerpt")]
    pool.sort(key=lambda a: (-opposite.get(a["id"], 0), -(a.get("authority") or 0), -(a.get("votes") or 0)))
    keep = ("id", "author", "badge", "url", "title", "excerpt", "votes", "camp", "created_at")
    return {
        "camp": camp,
        "camps": by_camp,
        "compared": len(per_answer),
        "agree_with": round(len(agreeing) / len(per_answer), 3) if per_answer else None,
        "agreeing": agreeing,
        "read_next": [{k: a.get(k) for k in keep} for a in pool[:2]],
    }
