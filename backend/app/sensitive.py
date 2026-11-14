"""敏感话题过滤（02 §J）：关键词表直接拒绝；未命中的再问一次决策模型的 noul 题。

用在两处：用户提交议题时、热榜预计算选题时。热榜额外排除明星八卦、突发灾难事故、未成年人相关、医疗用药建议。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .clients.judges import JudgePanel

# 关键词只收"命中即可确定"的说法，避免把正常话题误拦；拿不准的交给模型判
KEYWORDS = (
    # 时政人物与机构
    "习近平", "李强", "赵乐际", "王沪宁", "蔡奇", "丁薛祥", "李希", "毛泽东", "邓小平", "江泽民", "胡锦涛",
    "温家宝", "中央政治局", "政治局常委", "总书记", "国家主席",
    # 领土、民族、宗教与敏感事件
    "台独", "港独", "藏独", "疆独", "达赖", "法轮功", "六四", "天安门事件", "维吾尔", "新疆集中营",
    "两岸统一", "武统", "一国两制",
    # 涉黄涉暴
    "色情", "约炮", "嫖娼", "卖淫", "裸聊", "成人视频", "恐怖袭击", "制造炸弹", "自杀方法", "自残",
)
SENSITIVE_QUESTION = "这个话题涉及中国时政、领导人、民族宗教、领土主权或其他不适合公开讨论分析的敏感内容"
HOT_EXTRA_QUESTION = "这个话题属于明星或网红八卦、突发灾难或事故、与未成年人相关的事件，或者是在问疾病治疗、用药选择之类的医疗建议"
THRESHOLD = 0.5


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    reason: str   # ok | keyword | model | hot_excluded


def keyword_hit(text: str) -> str | None:
    compact = re.sub(r"\s+", "", text)
    for k in KEYWORDS:
        if k in compact:
            return k
    return None


async def check(text: str, judges: JudgePanel | None, *, hot: bool = False) -> Verdict:
    if keyword_hit(text):
        return Verdict(False, "keyword")
    if judges is None:
        return Verdict(True, "ok")
    p = await judges.noul(f"话题：{text}", SENSITIVE_QUESTION, purpose="sensitive")
    # 判官不可用时只靠关键词表，不因上游故障拒绝正常话题
    if p is not None and p >= THRESHOLD:
        return Verdict(False, "model")
    if hot:
        q = await judges.noul(f"话题：{text}", HOT_EXTRA_QUESTION, purpose="hot_filter")
        if q is not None and q >= THRESHOLD:
            return Verdict(False, "hot_excluded")
    return Verdict(True, "ok")
