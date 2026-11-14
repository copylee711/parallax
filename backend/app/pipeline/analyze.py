"""阶段 E：阵营、共识与分歧（纯计算，不调外部服务）。见 docs/design/02-流水线与提示词.md §E。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

MIN_STATED_PER_ANSWER = 3     # 有效回答：表态命题数 ≥ 3
MIN_EFFECTIVE = 20            # 样本门槛
MIN_CAMP_SIZE = 3
KMEANS_RESTARTS = 20
SIL_NONE = 0.10               # 轮廓系数低于此值：没有清晰阵营
SIL_WEAK = 0.25               # 低于此值：用"倾向"措辞
MIN_STATED_IN_CAMP = 3        # 阵营在某命题上表态 < 3 人：记为未表态
CONSENSUS_BRIDGING = 0.6
CONSENSUS_MAX_OPPOSE = 0.1
CRUX_DIVISIVENESS = 0.7
MIN_STATED_FOR_KIND = 8
MAX_CONSENSUS = 5
MAX_CRUXES = 5
CONSENSUS_CANDIDATES = 8      # 交给精选（02 E.8b）的候选数
CRUX_CANDIDATES = 10
REPS_PER_SIDE = 3
VALUE = {"support": 1, "oppose": -1}
REDUNDANT_OVERLAP = 5         # 两条命题至少有这么多回答同时表态，才判断是否重复
REDUNDANT_AGREEMENT = 0.8     # 共同表态者里立场同向（或反向）的比例
REDUNDANT_TEXT = 0.3          # 两条命题文字的二字片段重合度（Jaccard）
# 两个条件同时满足才算同一个分歧。只看立场相关不行：阵营本来就是按主要分歧划的，几条主要分歧必然高度相关。


@dataclass
class AnswerMeta:
    id: str
    authority: int = 0
    votes: int = 0


@dataclass
class Analysis:
    sample_ok: bool
    camp_strength: str                       # none | weak | clear
    silhouette: float | None
    camps: list[dict]                        # Camp（不含 label，label 由 E1 命名）
    answer_camp: dict[str, str | None]
    answer_x: dict[str, float | None]
    props: dict[str, dict]                   # proposition_id -> 统计（Proposition 里除 id/text/type 外的字段）
    consensus: list[str]
    cruxes: list[dict]                       # [{"proposition", "sides": [{"camp", "stance", "answers"}]}]
    controversy: float
    notices: list[str] = field(default_factory=list)
    consensus_candidates: list[str] = field(default_factory=list)   # 精选前的候选，按桥接分排序
    crux_candidates: list[str] = field(default_factory=list)        # 精选前的候选，按分歧分排序、已文字去重


def kmeans(X: np.ndarray, k: int, rng: np.random.Generator, iters: int = 50) -> tuple[np.ndarray, np.ndarray]:
    """k-means++ 初始化的 Lloyd 迭代。返回 (标签, 中心)。"""
    n = len(X)
    centers = [X[rng.integers(n)]]
    for _ in range(1, k):
        d2 = np.min([((X - c) ** 2).sum(1) for c in centers], axis=0)
        total = d2.sum()
        centers.append(X[rng.integers(n)] if total == 0 else X[rng.choice(n, p=d2 / total)])
    C = np.array(centers, dtype=float)
    labels = np.zeros(n, dtype=int)
    for _ in range(iters):
        dist = ((X[:, None, :] - C[None, :, :]) ** 2).sum(2)
        new = dist.argmin(1)
        if _ > 0 and np.array_equal(new, labels):
            break
        labels = new
        for j in range(k):
            if (labels == j).any():
                C[j] = X[labels == j].mean(0)
    return labels, C


def silhouette(X: np.ndarray, labels: np.ndarray) -> float:
    ks = np.unique(labels)
    if len(ks) < 2:
        return -1.0
    D = np.sqrt(((X[:, None, :] - X[None, :, :]) ** 2).sum(2))
    s = np.zeros(len(X))
    for i in range(len(X)):
        own = labels == labels[i]
        n_own = own.sum() - 1
        a = D[i, own].sum() / n_own if n_own > 0 else 0.0
        b = min(D[i, labels == k].mean() for k in ks if k != labels[i])
        s[i] = 0.0 if n_own == 0 else (b - a) / max(a, b) if max(a, b) > 0 else 0.0
    return float(s.mean())


def best_partition(X: np.ndarray, seed: int = 7) -> tuple[np.ndarray | None, np.ndarray | None, float | None]:
    rng = np.random.default_rng(seed)
    best = (None, None, None)
    for k in (2, 3):
        if len(X) < k * MIN_CAMP_SIZE:
            continue
        for _ in range(KMEANS_RESTARTS):
            labels, C = kmeans(X, k, rng)
            if np.bincount(labels, minlength=k).min() < MIN_CAMP_SIZE:
                continue
            sil = silhouette(X, labels)
            if best[2] is None or sil > best[2] + 1e-9:
                best = (labels, C, sil)
    return best


def camp_axis(X: np.ndarray, C: np.ndarray) -> np.ndarray:
    """阵营轴坐标（02 E.3a）：两个阵营投影到中心连线；三个阵营投影到中心的主方向。归一到 0–1。"""
    if len(C) == 2:
        axis = C[1] - C[0]
    else:
        Cc = C - C.mean(0)
        axis = np.linalg.svd(Cc, full_matrices=False)[2][0]
    proj = X @ axis
    lo, hi = proj.min(), proj.max()
    return (proj - lo) / (hi - lo) if hi > lo else np.full(len(X), 0.5)


def bigram_jaccard(a: str, b: str) -> float:
    def grams(t: str) -> set[str]:
        t = re.sub(r"[^\w]", "", t)
        return {t[i:i + 2] for i in range(len(t) - 1)}
    A, B = grams(a), grams(b)
    return len(A & B) / len(A | B) if A | B else 0.0


def dedupe_redundant(ranked: list[str], prop_ids: list[str], S: np.ndarray, texts: dict[str, str] | None = None) -> list[str]:
    """去掉与排名更靠前的命题实为同一分歧的命题（互为否定或换个说法）。【实测】归并阶段会漏合并互为否定的命题。
    texts 为 None 时只看立场相关（仅供测试）。"""
    kept: list[str] = []
    for pid in ranked:
        col = S[:, prop_ids.index(pid)]
        dup = False
        for k in kept:
            other = S[:, prop_ids.index(k)]
            both = (col != 0) & (other != 0)
            if (both.sum() >= REDUNDANT_OVERLAP and abs((col[both] * other[both]).mean()) >= REDUNDANT_AGREEMENT
                    and (texts is None or bigram_jaccard(texts[pid], texts[k]) >= REDUNDANT_TEXT)):
                dup = True
                break
        if not dup:
            kept.append(pid)
    return kept


def analyze(answer_ids: list[str], prop_ids: list[str], labels: dict[str, dict[str, str]],
            confidence: dict[str, dict[str, float]] | None = None,
            meta: dict[str, AnswerMeta] | None = None, texts: dict[str, str] | None = None,
            pick_consensus: list[str] | None = None, pick_cruxes: list[str] | None = None) -> Analysis:
    """texts：命题文本，用于分歧去重；不给时去重只看立场相关。
    pick_*：精选（02 E.8b）后选定的共识与分歧，按给定顺序取前 5；只接受本来就在候选里的。"""
    """labels: content_id -> {proposition_id -> support|oppose|none|uncertain}。"""
    confidence = confidence or {}
    meta = meta or {}
    S = np.array([[VALUE.get(labels.get(a, {}).get(p, "none"), 0) for p in prop_ids] for a in answer_ids],
                 dtype=float).reshape(len(answer_ids), len(prop_ids))
    stated_per_answer = (S != 0).sum(1)
    eff_idx = np.where(stated_per_answer >= MIN_STATED_PER_ANSWER)[0]
    sample_ok = len(eff_idx) >= MIN_EFFECTIVE
    notices: list[str] = []

    answer_camp: dict[str, str | None] = {a: None for a in answer_ids}
    answer_x: dict[str, float | None] = {a: None for a in answer_ids}
    camp_ids: list[str] = []
    strength, sil = "none", None
    if not sample_ok:
        notices.append(f"表了态的回答只有 {len(eff_idx)} 个，样本不足，没有划分阵营。")
    else:
        X = S[eff_idx]
        lab, C, sil = best_partition(X)
        if lab is None or sil is None or sil < SIL_NONE:
            notices.append("观点呈连续分布，没有明显阵营。")
        else:
            strength = "weak" if sil < SIL_WEAK else "clear"
            if strength == "weak":
                notices.append("各方的界线不算清晰，下面说的是两种倾向，而不是壁垒分明的阵营。")
            xs = camp_axis(X, C)
            # 按阵营在轴上的平均位置从左到右编号 c1、c2、c3
            order = sorted(range(len(C)), key=lambda j: xs[lab == j].mean())
            rename = {j: f"c{i + 1}" for i, j in enumerate(order)}
            camp_ids = [rename[j] for j in order]
            for row, i in enumerate(eff_idx):
                answer_camp[answer_ids[i]] = rename[int(lab[row])]
                answer_x[answer_ids[i]] = round(float(xs[row]), 4)

    members = {c: [i for i, a in enumerate(answer_ids) if answer_camp[a] == c] for c in camp_ids}
    props: dict[str, dict] = {}
    for j, pid in enumerate(prop_ids):
        col = S[:, j]
        sup, opp = int((col > 0).sum()), int((col < 0).sum())
        by_camp, sup_g, net_g = {}, {}, {}
        for c in camp_ids:
            cc = col[members[c]]
            n = int((cc != 0).sum())
            s_rate = float((cc > 0).sum() / n) if n else 0.0
            o_rate = float((cc < 0).sum() / n) if n else 0.0
            by_camp[c] = {"stated": n, "support": round(s_rate, 3), "oppose": round(o_rate, 3)}
            if n >= MIN_STATED_IN_CAMP:
                sup_g[c], net_g[c] = s_rate, s_rate - o_rate
        participating = len(sup_g) >= 2
        props[pid] = {
            "stated_by": sup + opp, "support": sup, "oppose": opp, "by_camp": by_camp,
            "bridging": round(min(sup_g.values()), 3) if participating else None,
            "divisiveness": round(max(net_g.values()) - min(net_g.values()), 3) if participating else None,
        }

    consensus: list[str] = []
    crux_ids: list[str] = []
    cons_cand: list[str] = []
    crux_cand: list[str] = []
    if camp_ids:
        cand = [p for p, st in props.items() if st["bridging"] is not None and st["stated_by"] >= MIN_STATED_FOR_KIND
                and st["bridging"] >= CONSENSUS_BRIDGING and st["oppose"] / st["stated_by"] <= CONSENSUS_MAX_OPPOSE]
        cons_cand = sorted(cand, key=lambda p: -props[p]["bridging"])[:CONSENSUS_CANDIDATES]
        cand = [p for p, st in props.items() if p not in cons_cand and st["divisiveness"] is not None
                and st["stated_by"] >= MIN_STATED_FOR_KIND and st["divisiveness"] >= CRUX_DIVISIVENESS]
        crux_cand = dedupe_redundant(sorted(cand, key=lambda p: -props[p]["divisiveness"]), prop_ids, S, texts)[:CRUX_CANDIDATES]
        consensus = [p for p in (pick_consensus if pick_consensus is not None else cons_cand) if p in cons_cand][:MAX_CONSENSUS]
        crux_ids = [p for p in (pick_cruxes if pick_cruxes is not None else crux_cand) if p in crux_cand][:MAX_CRUXES]

    def rank(i: int, pid: str) -> tuple:
        a = answer_ids[i]
        m = meta.get(a, AnswerMeta(a))
        return (-confidence.get(a, {}).get(pid, 0.0), -m.authority, -m.votes)

    cruxes = []
    for pid in crux_ids:
        j = prop_ids.index(pid)
        sides = []
        for c in camp_ids:
            st = props[pid]["by_camp"][c]
            if st["stated"] < MIN_STATED_IN_CAMP:
                continue
            stance = "support" if st["support"] >= st["oppose"] else "oppose"
            want = VALUE[stance]
            picks = sorted((i for i in members[c] if S[i, j] == want), key=lambda i: rank(i, pid))
            sides.append({"camp": c, "stance": stance, "answers": [answer_ids[i] for i in picks[:REPS_PER_SIDE]]})
        cruxes.append({"proposition": pid, "sides": sides})

    camps = []
    n_eff = sum(len(v) for v in members.values())
    for c in camp_ids:
        others = [o for o in camp_ids if o != c]
        def lead(pid: str) -> float:
            bc = props[pid]["by_camp"]
            if bc[c]["stated"] < MIN_STATED_IN_CAMP:
                return -9.0
            return bc[c]["support"] - max(bc[o]["support"] for o in others)
        sig = [p for p in sorted(prop_ids, key=lambda p: -lead(p)) if lead(p) > 0][:3]
        top = sorted(members[c], key=lambda i: (-meta.get(answer_ids[i], AnswerMeta("")).authority,
                                                 -meta.get(answer_ids[i], AnswerMeta("")).votes))[:3]
        camps.append({"id": c, "size": len(members[c]), "share": round(len(members[c]) / n_eff, 3),
                      "signature": sig, "top_answers": [answer_ids[i] for i in top]})

    if camp_ids:
        top_div = sorted((st["divisiveness"] for st in props.values() if st["divisiveness"] is not None), reverse=True)[:3]
        controversy = float(np.clip(np.mean(top_div) / 2, 0, 1)) if top_div else 0.0
    else:
        mix = sorted((min(st["support"], st["oppose"]) / st["stated_by"] for st in props.values() if st["stated_by"]),
                     reverse=True)[:3]
        controversy = float(np.clip(np.mean(mix) * 2, 0, 1)) if mix else 0.0

    return Analysis(sample_ok=sample_ok, camp_strength=strength, silhouette=None if sil is None else round(sil, 3),
                    camps=camps, answer_camp=answer_camp, answer_x=answer_x, props=props,
                    consensus=consensus, cruxes=cruxes, controversy=round(controversy, 3), notices=notices,
                    consensus_candidates=cons_cand, crux_candidates=crux_cand)
