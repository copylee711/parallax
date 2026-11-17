"""把训练好的立场模型导出成 ONNX 并做 int8 动态量化，供服务器 CPU 推理（规格 04 §3、02 §D0）。

用法（本机，训练环境）：
    python training/export_onnx.py training/outputs/bge-v3-weights/runs/bge-v3 --out training/outputs/stance-v3-onnx \
        --check training/data/debate5_eval.jsonl

输出目录里有：
    model.int8.onnx      量化后的模型（服务器用这个）
    tokenizer.json       快速分词器（服务器用 tokenizers 库直接读，不装 transformers）
    calibration.json     温度、标签顺序、最大长度、先验校正用的类别分布
--check 会在给定数据的前 N 条上对比 PyTorch 与量化 ONNX 的预测，打印一致率和 CPU 单条耗时。
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer


def label_share(path: Path) -> dict[str, float]:
    from collections import Counter
    c = Counter(json.loads(l)["label"] for l in path.read_text(encoding="utf-8").split(chr(10)) if l.strip())   # 不用 splitlines：回答里有 U+2028
    n = sum(c.values())
    return {k: round(v / n, 4) for k, v in c.items()}


def export(model_dir: Path, out: Path, train: Path, val: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(model_dir)
    model = AutoModelForSequenceClassification.from_pretrained(model_dir).eval()
    enc = tok(["示例命题"], ["示例回答文本"], return_tensors="pt")
    fp32 = out / "model.fp32.onnx"
    if not (out / "model.int8.onnx").exists():
        export_graph(model, enc, fp32)
        from onnxruntime.quantization import QuantType, quantize_dynamic
        quantize_dynamic(str(fp32), str(out / "model.int8.onnx"), weight_type=QuantType.QInt8)
    # fp32 超过 2GB 时权重拆成了一堆外部文件，量化完就不需要了
    keep = {"model.int8.onnx", "tokenizer.json", "calibration.json"}
    for f in out.iterdir():
        if f.name not in keep:
            f.unlink()
    tok.backend_tokenizer.save(str(out / "tokenizer.json"))
    # 先验校正（02 §D0.1）：训练集的类别占比 vs 真实占比（验证集保持真实分布）
    cal = json.loads((model_dir / "calibration.json").read_text(encoding="utf-8"))
    cal["priors"] = {"train": label_share(train), "real": label_share(val)}
    cal["name"] = model_dir.name
    (out / "calibration.json").write_text(json.dumps(cal, ensure_ascii=False, indent=2), encoding="utf-8")
    print("导出完成", {p.name: f"{p.stat().st_size / 1e6:.0f} MB" for p in out.iterdir()})


def export_graph(model, enc, fp32: Path) -> None:
    with torch.no_grad():
        torch.onnx.export(
            model, (enc["input_ids"], enc["attention_mask"]), str(fp32),
            input_names=["input_ids", "attention_mask"], output_names=["logits"],
            dynamic_axes={"input_ids": {0: "batch", 1: "seq"}, "attention_mask": {0: "batch", 1: "seq"}, "logits": {0: "batch"}},
            opset_version=17, dynamo=False,
        )


def check(model_dir: Path, out: Path, data: Path, n: int) -> None:
    import onnxruntime as ort
    from tokenizers import Tokenizer

    cal = json.loads((out / "calibration.json").read_text(encoding="utf-8"))
    rows = [json.loads(l) for l in data.read_text(encoding="utf-8").split(chr(10)) if l.strip()][:n]
    tok = AutoTokenizer.from_pretrained(model_dir)
    model = AutoModelForSequenceClassification.from_pretrained(model_dir).eval()
    sess = ort.InferenceSession(str(out / "model.int8.onnx"), providers=["CPUExecutionProvider"])
    fast = Tokenizer.from_file(str(out / "tokenizer.json"))
    fast.enable_truncation(cal["max_length"], strategy="only_second")
    same = 0
    t_onnx = 0.0
    for r in rows:
        with torch.no_grad():
            e = tok([r["proposition"]], [r["text"]], truncation="only_second", max_length=cal["max_length"], return_tensors="pt")
            a = int(model(**e).logits.argmax(-1))
        enc = fast.encode(r["proposition"], r["text"])
        t0 = time.perf_counter()
        logits = sess.run(None, {"input_ids": np.array([enc.ids], dtype=np.int64),
                                 "attention_mask": np.array([enc.attention_mask], dtype=np.int64)})[0]
        t_onnx += time.perf_counter() - t0
        same += int(logits.argmax(-1)[0]) == a
    print(f"{len(rows)} 条：量化 ONNX 与 PyTorch 预测一致 {same / len(rows):.3f}；ONNX CPU 平均每条 {t_onnx / len(rows) * 1000:.0f} 毫秒")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--check", help="对比用的 jsonl（含 proposition、text）")
    ap.add_argument("--n", type=int, default=200)
    data = Path(__file__).parent / "data"
    ap.add_argument("--train", default=str(data / "train_v3.jsonl"), help="训练集，用来算训练分布")
    ap.add_argument("--val", default=str(data / "val_v3.jsonl"), help="验证集，用来算真实分布")
    args = ap.parse_args()
    model_dir, out = Path(args.model_dir), Path(args.out)
    if not (out / "calibration.json").exists():
        export(model_dir, out, Path(args.train), Path(args.val))
    if args.check:
        check(model_dir, out, Path(args.check), args.n)


if __name__ == "__main__":
    main()
