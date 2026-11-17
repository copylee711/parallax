"""自训立场小模型预筛（02 §D0）：判官之前先过一遍，只接走非常有把握的"未涉及"格子。

模型目录（PARALLAX_STANCE_MODEL）里有 training/export_onnx.py 导出的三个文件：
  model.int8.onnx   int8 动态量化的分类模型，输入 input_ids / attention_mask，输出 logits（标签顺序见 calibration）
  tokenizer.json    快速分词器
  calibration.json  labels、temperature、max_length、priors（训练分布与真实分布，用于先验校正 02 §D0.1）
CPU 推理放进线程，同一时间只跑一批（一个回答的全部命题），不阻塞事件循环。
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from ..db import Database
from .judges import Cell

log = logging.getLogger(__name__)

NONE_MIN = 0.97   # 02 §D0：P(none) 不低于它才接走


class StanceModel:
    def __init__(self, path: Path, db: Database, *, none_min: float = NONE_MIN, threads: int = 6):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self._np = np
        cal = json.loads((path / "calibration.json").read_text(encoding="utf-8"))
        self.name = cal.get("name") or path.name
        self.labels: list[str] = cal["labels"]
        self.temperature = float(cal.get("temperature", 1.0))
        priors = cal.get("priors") or {}
        train, real = priors.get("train") or {}, priors.get("real") or {}
        # 先验校正系数：真实占比 / 训练占比；缺数据时不校正
        self.adjust = np.array([(real.get(l, 1.0) / train[l]) if train.get(l) else 1.0 for l in self.labels], dtype=np.float64)
        self.none_idx = self.labels.index("none")
        self.none_min = none_min

        self.tok = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tok.enable_truncation(int(cal.get("max_length", 512)), strategy="only_second")
        pad_id = self.tok.token_to_id("<pad>")
        self.tok.enable_padding(pad_id=1 if pad_id is None else pad_id, pad_token="<pad>")

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(str(path / "model.int8.onnx"), opts, providers=["CPUExecutionProvider"])
        self.db = db
        self._lock = asyncio.Lock()

    @classmethod
    def load(cls, path: Path | None, db: Database, *, none_min: float = NONE_MIN) -> "StanceModel | None":
        """不设路径或加载失败时返回 None，流程退回只用判官。"""
        if not path:
            return None
        try:
            m = cls(Path(path), db, none_min=none_min)
            log.info("立场小模型已加载：%s（P(none) ≥ %.2f 时接走）", m.name, none_min)
            return m
        except Exception as e:  # noqa: BLE001 —— 缺文件、缺依赖、模型损坏都一样处理：不预筛
            log.warning("立场小模型加载失败，不预筛：%s", e)
            return None

    def probs(self, state: str, props: list[str]):
        """每条命题对这段回答的 [support, oppose, none] 概率（已做温度与先验校正），按 self.labels 顺序。"""
        np = self._np
        encs = self.tok.encode_batch([(p, state) for p in props])
        ids = np.array([e.ids for e in encs], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        logits = self.sess.run(None, {"input_ids": ids, "attention_mask": mask})[0].astype(np.float64) / self.temperature
        logits -= logits.max(axis=1, keepdims=True)
        p = np.exp(logits)
        p /= p.sum(axis=1, keepdims=True)
        p *= self.adjust
        p /= p.sum(axis=1, keepdims=True)
        return p

    async def prefilter(self, state: str, props: dict[str, str], topic_id: str | None = None) -> dict[str, Cell]:
        """返回被接走的格子（只有"未涉及"）；出错时返回空，全部交给判官。"""
        if not props:
            return {}
        ids = list(props)
        t0 = time.monotonic()
        try:
            async with self._lock:
                p = await asyncio.to_thread(self.probs, state, [props[i] for i in ids])
        except Exception as e:  # noqa: BLE001
            self.db.log_call(service="stance_model", purpose="prefilter", model=self.name, ok=False,
                             status=type(e).__name__, latency_ms=int((time.monotonic() - t0) * 1000), topic_id=topic_id)
            return {}
        out: dict[str, Cell] = {}
        for i, pid in enumerate(ids):
            pn = float(p[i, self.none_idx])
            if pn >= self.none_min:
                out[pid] = Cell("none", round(pn, 4), False, {self.name: ["none", round(pn, 4)]})
        self.db.log_call(service="stance_model", purpose="prefilter", model=self.name, ok=True,
                         status=f"接走 {len(out)}/{len(ids)}", latency_ms=int((time.monotonic() - t0) * 1000), topic_id=topic_id)
        return out
