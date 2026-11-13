import calendar

import pytest

from app.pipeline.retrieve import Arm, norm_title, plan_arms, topic_id_for
from app.timebands import BANDS, band_of, sort_by


def bj(y, m=1, d=1, h=0):
    return calendar.timegm((y, m, d, h, 0, 0, 0, 0, 0)) - 8 * 3600


def test_bands_are_contiguous_and_beijing_aligned():
    hist = [b for b in BANDS if b.start is not None]
    assert hist[0].start == bj(2012)
    for a, b in zip(hist, hist[1:]):
        assert a.end == b.start
    assert hist[-1].end == bj(2025)
    assert BANDS[-1].label == "recent" and BANDS[-1].sort_by is None
    assert hist[1].sort_by == f"CreateTime:none:({bj(2016)},{bj(2019)})"


def test_band_of():
    assert band_of(bj(2017, 6)) == "2016-2018"
    assert band_of(bj(2019) - 1) == "2016-2018"      # 北京时间 2018-12-31 23:59:59
    assert band_of(bj(2026, 3)) == "recent"
    assert band_of(0) is None


@pytest.mark.parametrize("args,expected", [
    (("VoteUpCount",), "VoteUpCount:desc"),
    (("CommentCount", "none", 10, None), "CommentCount:none:(10,)"),
    (("VoteUpCount", "asc", 10, 100), "VoteUpCount:asc:(10,100)"),
])
def test_sort_by(args, expected):
    assert sort_by(*args) == expected


@pytest.mark.parametrize("args", [("Foo",), ("VoteUpCount", "up"), ("VoteUpCount", "asc", 5, 1),
                                  ("VoteUpCount", "asc", -1, None)])
def test_sort_by_rejects_bad_input(args):
    with pytest.raises(ValueError):
        sort_by(*args)


def test_plan_arms_order():
    arms = plan_arms(["原问题", "问法二", "短词"])
    # 先跑原问题的全部 6 个时间片
    assert [a.name for a in arms[:6]] == [f"q0|{b.label}" for b in BANDS]
    # 再跑其余检索式的 recent
    assert [a.name for a in arms[6:8]] == ["q1|recent", "q2|recent"]
    # 最后按时间片轮转，不重复
    names = [a.name for a in arms]
    assert len(names) == len(set(names)) == 3 * 6


def test_topic_id_is_stable_across_punctuation_and_spaces():
    assert norm_title("考研 还是 工作？") == norm_title("考研还是工作")
    assert topic_id_for("考研还是工作?") == topic_id_for(" 考研还是工作 ")
    assert topic_id_for("考研还是工作").startswith("t_")
