"""用训练好的模型对标注集（或任意 cells.jsonl）预测，输出给 evaluate.py；同时报告 CPU 推理耗时。

用法：
  python training/predict.py training/runs/bge-v1 training/data/annotation.csv --out training/runs/bge-v1/annotation_pred.jsonl
  python training/predict.py training/runs/bge-v1 training/data/annotation.csv --device cpu   # 测 CPU 耗时
输入可以是 annotation.csv（列 id / proposition / text）或 JSONL（字段 proposition / text，id 缺省用行号）。
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from common import cell_id, read_jsonl, write_jsonl


def load_rows(path: str) -> list[dict]:
    if path.endswith(".csv"):
        with open(path, encoding="utf-8-sig") as f:
            return [{"id": r["id"], "proposition": r["proposition"], "text": r["text"]} for r in csv.DictReader(f)]
    rows = read_jsonl(path)
    return [{"id": r.get("id") or (cell_id(r) if "topic_id" in r else str(i)), "proposition": r["proposition"],
             "text": r["text"]} for i, r in enumerate(rows)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("inputs")
    ap.add_argument("--out")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--batch", type=int, default=16)
    args = ap.parse_args()

    calib = json.loads(Path(args.model_dir, "calibration.json").read_text(encoding="utf-8"))
    labels, temp = calib["labels"], calib["temperature"]
    tok = AutoTokenizer.from_pretrained(args.model_dir)
    model = AutoModelForSequenceClassification.from_pretrained(args.model_dir).to(args.device).eval()
    rows = load_rows(args.inputs)

    out, t0 = [], time.perf_counter()
    with torch.inference_mode():
        for i in range(0, len(rows), args.batch):
            chunk = rows[i:i + args.batch]
            enc = tok([r["proposition"] for r in chunk], [r["text"] for r in chunk], truncation="only_second",
                      max_length=calib["max_length"], padding=True, return_tensors="pt").to(args.device)
            probs = torch.softmax(model(**enc).logits / temp, -1).cpu().tolist()
            for r, p in zip(chunk, probs):
                k = max(range(len(labels)), key=lambda j: p[j])
                out.append({"id": r["id"], "label": labels[k], "confidence": round(p[k], 4),
                            "probs": {l: round(x, 4) for l, x in zip(labels, p)}})
    dt = time.perf_counter() - t0
    print(f"{len(rows)} 条，{dt:.1f} 秒，平均每条 {1000 * dt / max(1, len(rows)):.0f} 毫秒（{args.device}，batch {args.batch}）")
    if args.out:
        write_jsonl(args.out, out)
        print("→", args.out)


if __name__ == "__main__":
    main()
