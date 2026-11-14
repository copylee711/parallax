"""训练脚本共用：标签、输入格式、读写 JSONL、宏 F1。只用标准库。"""
from __future__ import annotations

import json
from pathlib import Path

LABELS = ["support", "oppose", "none"]          # 模型输出顺序，接入后端时以 calibration.json 为准
LABEL_ZH = {"support": "支持", "oppose": "反对", "none": "未涉及"}
ZH_LABEL = {v: k for k, v in LABEL_ZH.items()}
MAX_LENGTH = 512
# 句对输入：第一句是命题，第二句是回答摘要；截断只截回答
INPUT_FORMAT = {"text_a": "proposition", "text_b": "text", "truncation": "only_second"}


def read_jsonl(path: str | Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: str | Path, rows) -> int:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def cell_id(row: dict) -> str:
    return f"{row['topic_id']}|{row['answer_id']}|{row.get('proposition_id') or row['proposition']}"


def macro_f1(gold: list[str], pred: list[str], labels=LABELS) -> dict:
    """返回 {macro_f1, accuracy, per_label: {label: {p, r, f1, n}}}。pred 里不在 labels 中的值（如 uncertain）算错。"""
    per = {}
    for lab in labels:
        tp = sum(1 for g, p in zip(gold, pred) if g == lab and p == lab)
        fp = sum(1 for g, p in zip(gold, pred) if g != lab and p == lab)
        fn = sum(1 for g, p in zip(gold, pred) if g == lab and p != lab)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per[lab] = {"p": round(prec, 3), "r": round(rec, 3), "f1": round(f1, 3), "n": sum(1 for g in gold if g == lab)}
    acc = sum(1 for g, p in zip(gold, pred) if g == p) / len(gold) if gold else 0.0
    return {"macro_f1": round(sum(v["f1"] for v in per.values()) / len(labels), 4), "accuracy": round(acc, 4),
            "per_label": per}


def cohen_kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    if not n:
        return 0.0
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    cats = set(a) | set(b)
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0
