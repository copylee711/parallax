"""检索时间片与知乎搜索 SortBy 参数。

实测：排序与赞同数 / 评论数范围过滤都不扩大召回，只有 CreateTime 范围过滤能换一批结果。
边界按北京时间整年计算，写成常量，不在运行时按本地时区算。
"""
from __future__ import annotations

from dataclasses import dataclass


def _bj_year_start(year: int) -> int:
    # 北京时间 year-01-01 00:00 对应的 UTC 秒数
    import calendar
    return calendar.timegm((year, 1, 1, 0, 0, 0, 0, 0, 0)) - 8 * 3600


@dataclass(frozen=True)
class Band:
    label: str
    start: int | None  # 含
    end: int | None    # 含

    @property
    def sort_by(self) -> str | None:
        if self.start is None:
            return None
        return create_time_range(self.start, self.end)


BANDS: tuple[Band, ...] = (
    Band("2012-2015", _bj_year_start(2012), _bj_year_start(2016)),
    Band("2016-2018", _bj_year_start(2016), _bj_year_start(2019)),
    Band("2019-2020", _bj_year_start(2019), _bj_year_start(2021)),
    Band("2021-2022", _bj_year_start(2021), _bj_year_start(2023)),
    Band("2023-2024", _bj_year_start(2023), _bj_year_start(2025)),
    Band("recent", None, None),
)
BAND_BY_LABEL = {b.label: b for b in BANDS}

SORT_FIELDS = ("CommentCount", "VoteUpCount", "EditTime", "CreateTime")
SORT_DIRECTIONS = ("asc", "desc", "none")


def sort_by(field: str, direction: str = "desc", lo: int | None = None, hi: int | None = None) -> str:
    """构造 `字段:方向:(最小值,最大值)`。范围两端包含；空边界表示不限。"""
    if field not in SORT_FIELDS:
        raise ValueError(f"unsupported sort field: {field}")
    if direction.lower() not in SORT_DIRECTIONS:
        raise ValueError(f"unsupported sort direction: {direction}")
    if lo is None and hi is None:
        return f"{field}:{direction}"
    for v in (lo, hi):
        if v is not None and (not isinstance(v, int) or v < 0):
            raise ValueError("range bounds must be non-negative integers")
    if lo is not None and hi is not None and lo > hi:
        raise ValueError("lower bound greater than upper bound")
    return f"{field}:{direction}:({'' if lo is None else lo},{'' if hi is None else hi})"


def create_time_range(start: int, end: int | None) -> str:
    return sort_by("CreateTime", "none", start, end)


def band_of(ts: int | None) -> str | None:
    """回答创建时间落在哪个历史时间片；2025 年及以后归为 recent。"""
    if not ts:
        return None
    for b in BANDS:
        if b.start is not None and b.start <= ts < b.end:
            return b.label
    return "recent" if ts >= _bj_year_start(2025) else None
