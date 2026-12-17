# -*- coding: utf-8 -*-
"""little-saddle · 工单识别。

从一段自然语言里判断「这是不是一个要我去做事的指令」，并提取编号。

## 为什么需要它

对面是无文件权限的聊天助手，它不会给你结构化 JSON。
它只会在对话里写一段话，比如：

```
【小马鞍测试】BRIDGE-002：仅验证跨客户端工单读取，不执行任何施工。
```

或者一大段中文，中间夹着任务要求。

你需要判断：**这条是任务，还是闲聊/评价/寒暄？**

## 判定策略

```
1 太短           → 不是任务
2 有明确编号     → 高置信任务
3 有任务关键词   → 低置信任务（仍需人工确认）
4 纯闲聊         → 不是任务
```

刻意保守：**宁可漏判让人补一句，不要误判让我乱开工。**
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .parser import Message, Order


# ============================================================ 配置

#: 工单编号的常见写法
ORDER_MARKERS = (
    re.compile(r"【(?P<id>[^】]{2,60})】"),
    re.compile(r"工单\s*[:：]?\s*(?P<id>[A-Z][A-Z0-9\-_]{2,})"),
    re.compile(r"order[_\s]*id\s*[:：]\s*(?P<id>[\w\-]+)", re.I),
    re.compile(r"#(?P<id>[A-Z]{2,}-?\d{1,4})"),
    re.compile(r"\b(?P<id>[A-Z]{2,}-\d{2,})\b"),
)

#: 表示「要你做事」的关键词
ORDER_KEYWORDS = (
    "工单", "任务", "施工", "需求", "发布", "实现", "修复", "改造",
    "请实现", "请做", "请加", "请改", "请修", "请新增", "请准备",
    "需要实现", "需要增加", "需要你", "需要加",
    "要实现", "改一下", "做成", "加上", "补充",
    "task", "implement", "fix", "please add", "please create",
)

#: 闲聊 / 评价特征（出现这些且无编号 → 倾向判为非任务）
CHITCHAT_KEYWORDS = (
    "哈哈", "辛苦了", "谢谢", "么么", "好可爱", "不错", "赞",
    "haha", "thanks", "good job", "well done",
)

#: 明确表示「不做事」的短语 —— 命中则强制判为非任务
NO_ACTION_PHRASES = (
    "不修改代码", "不执行任何施工", "不重新开启", "本轮测试结束",
    "不触发后续施工", "仅验证", "不启动正式工程", "不要执行",
    "no code changes", "do not execute",
)


# ============================================================ 识别器

class OrderDetector:
    """判断一条消息是不是工单。"""

    @staticmethod
    def detect(msg: Message, min_len: int = 10) -> Order | None:
        """返回 Order 或 None。

        只有 ``sender == "assistant"`` 的消息才会被判定为目标工单，
        因为我们要找的是「对面给我的任务」。
        """
        if msg.sender != "assistant":
            return None

        text = (msg.text or "").strip()
        if len(text) < min_len:
            return None

        # 明确说「不做事」的，直接排除
        for phrase in NO_ACTION_PHRASES:
            if phrase in text:
                return None

        oid = ""
        for pat in ORDER_MARKERS:
            m = pat.search(text)
            if m:
                oid = m.group("id").strip()
                break

        has_kw = any(k in text.lower() or k in text for k in ORDER_KEYWORDS)
        is_chat = any(k in text.lower() or k in text for k in CHITCHAT_KEYWORDS)

        # 有编号 → 认
        if oid:
            return Order(order_id=oid,
                         title=_extract_title(text),
                         body=text, raw=text, parsed=True)

        # 有关键词且不是纯闲聊 → 认（低置信）
        if has_kw and not is_chat:
            return Order(order_id=f"AUTO-{msg.hash}",
                         title=_extract_title(text),
                         body=text, raw=text, parsed=False)

        return None

    @staticmethod
    def detect_all(messages: list, min_len: int = 10) -> list:
        """批量识别。"""
        out = []
        for m in messages:
            o = OrderDetector.detect(m, min_len)
            if o is not None:
                out.append(o)
        return out


def _extract_title(text: str) -> str:
    """从正文里取一个标题。

    优先 Markdown 标题行，其次第一个非分隔线的短句。
    """
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]

    for s in lines:
        if s.startswith("#"):
            cand = s.lstrip("#").strip("*_` ").strip()
            if cand:
                return cand

    for s in lines:
        if set(s) <= set("-_=* "):
            continue
        cand = s.strip("*_` ").strip()
        if cand:
            return cand

    return (text or "")[:50]
