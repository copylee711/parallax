"""把配置、数据库与各客户端装配在一起，供 API 与命令行共用。"""
from __future__ import annotations

from dataclasses import dataclass

from .clients.judges import JudgePanel
from .clients.llm import LLMClient
from .clients.stance_model import StanceModel
from .clients.zhihu import ZhihuClient
from .config import Settings
from .db import Database

SEARCH_RESERVE = 200  # 低于这个剩余次数就不再接受新分析，留给热榜预计算与重试


@dataclass
class Services:
    settings: Settings
    db: Database
    zhihu: ZhihuClient | None
    llm: LLMClient | None
    judges: JudgePanel | None

    @classmethod
    def create(cls, settings: Settings) -> "Services":
        db = Database(settings.db_path)
        llm = LLMClient(settings, db) if settings.providers else None
        judges = JudgePanel.from_settings(settings, db, llm=llm) if (settings.judges or llm) else None
        if judges is not None:
            judges.prefilter = StanceModel.load(settings.stance_model, db, none_min=settings.stance_none_min)
        return cls(
            settings=settings,
            db=db,
            zhihu=ZhihuClient(settings, db) if settings.zhihu_secrets else None,
            llm=llm,
            judges=judges,
        )

    async def aclose(self) -> None:
        for c in (self.zhihu, self.llm, self.judges):
            if c is not None:
                await c.aclose()

    async def status(self) -> dict:
        search_remaining = 0
        keys_ok = 0
        if self.zhihu:
            for entry in await self.zhihu.quota():
                if not entry["ok"]:
                    continue
                keys_ok += 1
                for item in entry["items"]:
                    if item.get("APIID") == "zhihu_search":
                        search_remaining += int(item.get("RemainingQuota", 0))
        provider = self.llm.active_provider() if self.llm else None
        judges = self.judges.available() if self.judges else []
        return {
            "zhihu": {"search_remaining": search_remaining, "keys": keys_ok},
            "llm": {"provider": provider},
            "judges": judges,
            "stance_model": self.judges.prefilter.name if self.judges and self.judges.prefilter else None,
            "accepting": bool(keys_ok and search_remaining > SEARCH_RESERVE and provider and judges),
        }
