"""快答组件校验（规格 01 §6.3、07 §3）。

模型只给组件的骨架和来源 id；这里负责：
- 剔除不存在的来源 id，没有来源支撑的条目丢弃；
- 数字规则：组件里的每个数字都必须原样出现在该条目引用的来源摘要（或问题本身）里；
- 引文、提及次数这类由后端从来源表里取的数据，在这里补上。
校验不过返回 None，调用方整行丢弃。
"""
from __future__ import annotations

import re
from typing import Any

MAX_WIDGETS = 3
VERDICTS = {"属实", "不实", "存疑", "部分属实"}
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*%?")
QUOTE_LEN = 120
# 立场条的说法必须是能表态的陈述句；问句、"A 还是 B"没法赞同或反对
QUESTION_LIKE = re.compile(r"还是|[吗么呢？?]$|^(是否|是不是|会不会|能不能)")


def numbers(text: str) -> list[str]:
    return NUM_RE.findall(text or "")


def _norm_num(n: str) -> str:
    return n.replace(",", "")


class Checker:
    def __init__(self, sources: list[dict], question: str):
        self.by_id = {s["id"]: s for s in sources}
        self.question = question

    def ids(self, value: Any, limit: int = 6) -> list[str]:
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return []
        out = []
        for v in value:
            v = str(v).strip().strip("[]")
            if v in self.by_id and v not in out:
                out.append(v)
        return out[:limit]

    def haystack(self, sids: list[str]) -> str:
        parts = [self.question] + [self.by_id[s]["title"] + "\n" + self.by_id[s]["text"] for s in sids]
        return _norm_num("\n".join(parts))

    def nums_ok(self, texts: list[str], sids: list[str]) -> bool:
        hay = self.haystack(sids)
        for t in texts:
            for n in numbers(t):
                n = _norm_num(n)
                if n not in hay and n.rstrip("%") not in hay:
                    return False
        return True


def _s(v: Any, limit: int = 60) -> str:
    return str(v or "").strip()[:limit]


def _items(c: Checker, raw: Any, fields: tuple[str, ...], limit: int, need_sources: bool = True) -> list[dict]:
    out = []
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict):
            continue
        sids = c.ids(it.get("sources"))
        if need_sources and not sids:
            continue
        item = {f: _s(it.get(f), 80 if f == "text" else 40) for f in fields}
        if not any(item.values()) or not c.nums_ok(list(item.values()), sids):
            continue
        out.append({**item, "sources": sids})
        if len(out) >= limit:
            break
    return out


def check_widget(raw: Any, c: Checker) -> dict | None:
    """校验一个组件。返回规范化后的组件（不含 id / after），不合规返回 None。"""
    if not isinstance(raw, dict):
        return None
    kind = raw.get("kind")
    if kind == "stance_bar":
        claim = _s(raw.get("claim"), 50)
        if not claim or QUESTION_LIKE.search(claim) or not c.nums_ok([claim], list(c.by_id)):
            return None
        return {"kind": kind, "claim": claim, "pending": True}
    if kind == "compare_cards":
        sides = {}
        for side in ("left", "right"):
            d = raw.get(side)
            if not isinstance(d, dict):
                return None
            sids = c.ids(d.get("sources"))
            points = [_s(p, 60) for p in (d.get("points") or []) if _s(p)][:4]
            title = _s(d.get("title"), 20)
            if not title or not points or not sids or not c.nums_ok([title, *points], sids):
                return None
            sides[side] = {"title": title, "points": points, "sources": sids}
        return {"kind": kind, **sides}
    if kind == "pros_cons":
        pros = _items(c, raw.get("pros"), ("text",), 4)
        cons = _items(c, raw.get("cons"), ("text",), 4)
        return {"kind": kind, "pros": pros, "cons": cons} if pros and cons else None
    if kind == "steps":
        items = _items(c, raw.get("items"), ("title", "text"), 8)
        return {"kind": kind, "items": items} if len(items) >= 2 else None
    if kind == "timeline":
        items = _items(c, raw.get("items"), ("label", "text"), 6)
        return {"kind": kind, "items": items} if len(items) >= 2 else None
    if kind == "ranking":
        out = []
        zhihu = [s for s in c.by_id.values() if s["kind"] == "zhihu"]
        for it in raw.get("items") if isinstance(raw.get("items"), list) else []:
            name = _s(it.get("name") if isinstance(it, dict) else it, 24)
            if not name or any(o["name"] == name for o in out):
                continue
            low = name.lower()
            hits = [s["id"] for s in zhihu if low in (s["title"] + s["text"]).lower()]
            if hits:
                out.append({"name": name, "count": len(hits), "sources": hits})
        out.sort(key=lambda o: -o["count"])
        return {"kind": kind, "items": out[:6]} if len(out) >= 2 else None
    if kind == "table":
        cols = [_s(x, 16) for x in (raw.get("columns") or []) if _s(x)][:4]
        rows = []
        for r in raw.get("rows") if isinstance(raw.get("rows"), list) else []:
            if not isinstance(r, dict):
                continue
            sids = c.ids(r.get("sources"))
            cells = [_s(x, 40) for x in (r.get("cells") or [])][:len(cols)]
            label = _s(r.get("label"), 20)
            if not label or not sids or len(cells) != len(cols) or not c.nums_ok([label, *cells], sids):
                continue
            rows.append({"label": label, "cells": cells, "sources": sids})
        return {"kind": kind, "columns": cols, "rows": rows[:6]} if cols and len(rows) >= 2 else None
    if kind == "chart":
        typ = raw.get("type") if raw.get("type") in ("bar", "line") else "bar"
        pts = []
        for p in raw.get("points") if isinstance(raw.get("points"), list) else []:
            if not isinstance(p, dict):
                continue
            sids = c.ids(p.get("source"), 1)
            label = _s(p.get("label"), 16)
            val = str(p.get("value", "")).strip()
            try:
                num = float(_norm_num(val).rstrip("%"))
            except ValueError:
                continue
            if not sids or not label or not c.nums_ok([val, label], sids):
                continue
            pts.append({"label": label, "value": num, "source": sids[0]})
        if len(pts) < 3:
            return None
        return {"kind": kind, "type": typ, "title": _s(raw.get("title"), 30), "unit": _s(raw.get("unit"), 8),
                "points": pts[:8]}
    if kind == "flow":
        sids = c.ids(raw.get("sources"))
        nodes, seen = [], set()
        for n in raw.get("nodes") if isinstance(raw.get("nodes"), list) else []:
            if isinstance(n, dict) and _s(n.get("id")) and _s(n.get("label")) and n["id"] not in seen:
                seen.add(str(n["id"]))
                nodes.append({"id": str(n["id"]), "label": _s(n["label"], 20)})
        nodes = nodes[:8]
        keep = {n["id"] for n in nodes}
        edges = [{"from": str(e["from"]), "to": str(e["to"]), "label": _s(e.get("label"), 12)}
                 for e in (raw.get("edges") or []) if isinstance(e, dict)
                 and str(e.get("from")) in keep and str(e.get("to")) in keep][:10]
        texts = [n["label"] for n in nodes] + [e["label"] for e in edges]
        if len(nodes) < 2 or not edges or not sids or not c.nums_ok(texts, sids):
            return None
        return {"kind": kind, "nodes": nodes, "edges": edges, "sources": sids, "schematic": True}
    if kind == "quote_wall":
        items = []
        for it in raw.get("items") if isinstance(raw.get("items"), list) else []:
            sid = c.ids(it.get("source") if isinstance(it, dict) else it, 1)
            if not sid or any(i["source"] == sid[0] for i in items):
                continue
            s = c.by_id[sid[0]]
            if s["kind"] != "zhihu":
                continue
            note = _s(it.get("note") if isinstance(it, dict) else "", 20)
            if note and not c.nums_ok([note], sid):
                note = ""
            items.append({"source": s["id"], "note": note, "quote": s["text"][:QUOTE_LEN],
                          "author": s["author"], "url": s["url"], "votes": s["votes"]})
        return {"kind": kind, "items": items[:4]} if items else None
    if kind == "metric":
        sids = c.ids(raw.get("source"), 1)
        value, label = _s(raw.get("value"), 16), _s(raw.get("label"), 30)
        if not sids or not value or not label or not numbers(value) or not c.nums_ok([value, label], sids):
            return None
        return {"kind": kind, "value": value, "label": label, "source": sids[0]}
    if kind == "evidence_table":
        rows = []
        for r in raw.get("rows") if isinstance(raw.get("rows"), list) else []:
            if not isinstance(r, dict) or r.get("verdict") not in VERDICTS:
                continue
            sids = c.ids(r.get("sources"))
            claim = _s(r.get("claim"), 50)
            if claim and sids and c.nums_ok([claim], sids):
                rows.append({"claim": claim, "verdict": r["verdict"], "sources": sids})
        return {"kind": kind, "rows": rows[:5]} if rows else None
    return None
