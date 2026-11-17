---
language: zh
license: apache-2.0
base_model: BAAI/bge-reranker-v2-m3
pipeline_tag: text-classification
tags: [stance-detection, chinese, zhihu, onnx]
---

# parallax-stance-v3

中文立场三分类小模型：给定一条**命题**和一段**回答**，判断回答作者对命题的立场——`support`（支持）、`oppose`（反对）、`none`（未涉及）。

它是知乎黑客松 S3 作品 [Parallax](https://parallax.copylee.cn) 的一部分：Parallax 把知乎上一场争论里的回答画成星图，每个格子（回答 × 命题）的立场原本由两个线上判官合议给出；这个小模型设计为在判官之前先过一遍，只接走它非常有把握的"未涉及"格子，减少判官调用。实测 Parallax 的服务器 CPU（无 VNNI）上单个格子要 2.6–3.2 秒，一个议题约 1000 个格子，所以线上目前没有启用，判官照常判全部格子。

## 训练

- 底座：`BAAI/bge-reranker-v2-m3`（0.6B），换成 3 类输出头，全量微调 3 轮（Kaggle T4 ×2）。
- 数据：Parallax 线上分析过的 123 个知乎议题。标签来自两个判官（决策模型 / 大模型）**一致且都高置信**的格子，属于监督蒸馏。按议题划分训练与验证，标注集议题与评测议题整体留出。
- 训练集 34,874 条（支持 17,710 / 反对 3,164 / 未涉及 14,000，"未涉及"下采样过），验证集 6,591 条（真实分布）。
- 训练数据含知乎回答原文摘要，**不公开**。
- 输入格式：`text_a = 命题`，`text_b = 回答`，最长 512 token，只截断回答。

## 评测

`debate5_eval`：5 个从未参与训练与验证的争鸣题，2,767 条（判官高置信一致的格子）。

| 版本 | macro F1 | 反对 P / R / F1 | 支持 F1 | 未涉及 F1 |
|---|---|---|---|---|
| v1（2.4 万条早期数据） | 0.785 | — / 0.50 / 0.60 | 0.84 | 0.92 |
| v3 | 0.822 | 0.67 / 0.70 / 0.686 | 0.851 | 0.929 |
| v3 + 先验校正 | 0.831 | 0.72 / 0.68 / 0.696 | — | 0.937 |

**先验校正**：因为训练时下采样了"未涉及"，推理时把每类概率乘以（真实占比 ÷ 训练占比）再归一化，占比在 `onnx/calibration.json` 的 `priors` 里。

评测集只含两个判官都很有把握的格子，真实场景里难判的格子更多，准确率会低于上表。人工标注集还在标注中。

## 文件

- 根目录：PyTorch 权重（`model.safetensors`）、分词器、`calibration.json`（温度缩放 T=2.55 与验证集指标）。
- `onnx/`：int8 动态量化的 ONNX 模型、`tokenizer.json`、带先验的 `calibration.json`，CPU 推理用。

## 用法

```python
from transformers import AutoModelForSequenceClassification, AutoTokenizer
import torch
tok = AutoTokenizer.from_pretrained("Copy101/parallax-stance-v3")
model = AutoModelForSequenceClassification.from_pretrained("Copy101/parallax-stance-v3").eval()
enc = tok(["年轻人应该早点结婚"], ["我觉得没必要着急，先把自己的生活过好。"], truncation="only_second", max_length=512, return_tensors="pt")
probs = torch.softmax(model(**enc).logits / 2.55, -1)[0]   # 顺序：support, oppose, none
```

## 局限

- 标签来自模型判官的蒸馏，不是人工标注；判官本身的偏差会被继承。
- "反对"类最弱（约三成判错），所以设计上只用它接走高置信的"未涉及"，支持与反对仍交给判官。
- CPU 推理慢：int8 ONNX 在 Xeon 8173M 上单条 512 token 约 2.6–3.2 秒，在较新的桌面 CPU 上约 0.36 秒。量化版与 PyTorch 在 200 条上预测一致 98%。
- 训练议题以知乎争鸣题为主（约 80%），其他题型（口碑、攻略、推荐等）样本较少。
