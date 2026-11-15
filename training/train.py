"""微调立场三分类小模型（句对：命题 × 回答摘要 → 支持 / 反对 / 未涉及）。在 Kaggle / Colab 的 T4 上跑。

用法：
  pip install -r training/requirements.txt
  python training/train.py --base BAAI/bge-reranker-v2-m3 --out training/runs/bge-v1
  python training/train.py --base jhu-clsp/mmBERT-base --out training/runs/mmbert-v1

输出目录：模型权重与分词器（save_pretrained 格式）+ calibration.json（标签顺序、输入格式、温度、验证集指标）。
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import Dataset
from transformers import (AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding, Trainer,
                          TrainingArguments, set_seed)

from common import INPUT_FORMAT, LABELS, MAX_LENGTH, macro_f1, read_jsonl

DATA = Path(__file__).parent / "data"


class PairDataset(Dataset):
    def __init__(self, rows: list[dict], tok, max_length: int):
        self.enc = tok([r["proposition"] for r in rows], [r["text"] for r in rows],
                       truncation=INPUT_FORMAT["truncation"], max_length=max_length)
        self.labels = [LABELS.index(r["label"]) for r in rows]

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, i: int) -> dict:
        item = {k: v[i] for k, v in self.enc.items()}
        item["labels"] = self.labels[i]
        return item


def class_weights(rows: list[dict]) -> torch.Tensor:
    """按类别频率的倒数开方加权："未涉及"占多数（04 §3 类别平衡）。"""
    cnt = Counter(r["label"] for r in rows)
    w = [1.0 / math.sqrt(max(1, cnt[l])) for l in LABELS]
    s = sum(w) / len(w)
    return torch.tensor([x / s for x in w], dtype=torch.float)


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    """在验证集上网格搜索温度，最小化负对数似然。"""
    best_t, best_nll = 1.0, float("inf")
    lt = torch.tensor(logits, dtype=torch.float)
    lb = torch.tensor(labels)
    for t in np.arange(0.5, 5.01, 0.05):
        nll = F.cross_entropy(lt / float(t), lb).item()
        if nll < best_nll:
            best_t, best_nll = float(t), nll
    return round(best_t, 2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="Hugging Face 上的底座模型名")
    ap.add_argument("--out", required=True)
    ap.add_argument("--train", default=str(DATA / "train.jsonl"))
    ap.add_argument("--val", default=str(DATA / "val.jsonl"))
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--grad-accum", type=int, default=1)
    ap.add_argument("--max-length", type=int, default=MAX_LENGTH)
    ap.add_argument("--limit", type=int, default=0, help="只用前 N 条训练（先跑通流程用）")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-grad-ckpt", action="store_true",
                    help="关掉梯度检查点（默认开：省大半显存，慢 20–30%%；T4 上 0.6B 底座 × 512 长度不开会显存不够）")
    args = ap.parse_args()
    set_seed(args.seed)

    train_rows, val_rows = read_jsonl(args.train), read_jsonl(args.val)
    if args.limit:
        train_rows = train_rows[: args.limit]
    print("train", len(train_rows), Counter(r["label"] for r in train_rows))
    print("val", len(val_rows), Counter(r["label"] for r in val_rows))

    tok = AutoTokenizer.from_pretrained(args.base)
    # bge-reranker 之类自带 1 维输出头，ignore_mismatched_sizes 让它换成 3 类的新头
    model = AutoModelForSequenceClassification.from_pretrained(
        args.base, num_labels=len(LABELS), id2label=dict(enumerate(LABELS)),
        label2id={l: i for i, l in enumerate(LABELS)}, ignore_mismatched_sizes=True)
    weights = class_weights(train_rows)
    print("class weights", dict(zip(LABELS, weights.tolist())))

    def loss_func(outputs, labels, num_items_in_batch=None):
        logits = outputs["logits"]
        loss = F.cross_entropy(logits, labels, weight=weights.to(logits.device), reduction="sum")
        # 本批（含梯度累积）的样本总数。单卡时是一个数；Kaggle 双卡（DataParallel）时 transformers 把"总数 // 卡数"
        # 复制成每张卡一份的张量 [n/2, n/2]，而这里拿到的 logits 已经汇总了两张卡，所以要加回总数
        n = num_items_in_batch
        if n is None:
            n = labels.numel()
        elif torch.is_tensor(n):
            n = n.sum().to(logits.device)
        return loss / n

    def metrics(p) -> dict:
        pred = p.predictions.argmax(-1)
        m = macro_f1([LABELS[i] for i in p.label_ids], [LABELS[i] for i in pred])
        return {"macro_f1": m["macro_f1"], "accuracy": m["accuracy"]}

    # 预热步数自己算：新版 transformers 去掉了 warmup_ratio 参数
    total_steps = math.ceil(len(train_rows) / (args.batch * args.grad_accum)) * args.epochs
    targs = TrainingArguments(
        output_dir=args.out, num_train_epochs=args.epochs, learning_rate=args.lr,
        per_device_train_batch_size=args.batch, per_device_eval_batch_size=args.batch * 2,
        gradient_accumulation_steps=args.grad_accum, warmup_steps=max(1, int(0.06 * total_steps)), weight_decay=0.01,
        eval_strategy="epoch", save_strategy="epoch", save_total_limit=1, load_best_model_at_end=True,
        metric_for_best_model="macro_f1", greater_is_better=True, logging_steps=50,
        fp16=torch.cuda.is_available(), report_to=[], seed=args.seed,
        gradient_checkpointing=not args.no_grad_ckpt)
    trainer = Trainer(model=model, args=targs, train_dataset=PairDataset(train_rows, tok, args.max_length),
                      eval_dataset=PairDataset(val_rows, tok, args.max_length),
                      data_collator=DataCollatorWithPadding(tok), compute_metrics=metrics, compute_loss_func=loss_func)
    trainer.train()

    out = trainer.predict(trainer.eval_dataset)
    temp = fit_temperature(out.predictions, out.label_ids)
    gold = [LABELS[i] for i in out.label_ids]
    pred = [LABELS[i] for i in out.predictions.argmax(-1)]
    val_metrics = macro_f1(gold, pred)
    # 验证集含 augment.py 合成的反向命题样本时，另报只算真实样本的指标（与 v1 可比）
    real = [i for i, r in enumerate(val_rows) if not r.get("synthetic")]
    val_real = macro_f1([gold[i] for i in real], [pred[i] for i in real]) if len(real) < len(val_rows) else None
    trainer.save_model(args.out)
    tok.save_pretrained(args.out)
    calib = {"base": args.base, "labels": LABELS, "max_length": args.max_length, "input_format": INPUT_FORMAT,
             "temperature": temp, "val": val_metrics, "val_real": val_real, "n_train": len(train_rows),
             "n_val": len(val_rows), "args": vars(args)}
    Path(args.out, "calibration.json").write_text(json.dumps(calib, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(calib, ensure_ascii=False, indent=2))
    # 最好的一轮已经存在 args.out 里；中间检查点（含优化器状态，每个 6–7 GB）删掉，免得撑爆 Kaggle 20 GB 的输出上限
    for ck in Path(args.out).glob("checkpoint-*"):
        shutil.rmtree(ck, ignore_errors=True)


if __name__ == "__main__":
    main()
