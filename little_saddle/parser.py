# -*- coding: utf-8 -*-
"""little-saddle · ChatGPT 网页面板 UI 自动化通道。

读取一个固定的 ChatGPT 网页（侧栏或独立标签页）的可访问性树，
从中提取对话内容、识别工单、并写入回执。

## 它解决什么问题

很多协作场景里，一方是**能跑工具和文件的 agent**，另一方是
**只能说话、没有文件系统权限的网页聊天助手**。两者之间没有 API。

这个模块用操作系统级的可访问性树（UI Automation / Accessibility API）
当桥梁：

```
    网页聊天助手（无 API、无文件权限）
              ↕  可访问性树
    本模块（读文本、写输入框、点发送）
              ↕
    你的 agent（能跑工具）
```

## 平台

当前实现在 **Windows + UI Automation** 下验证。
其他平台需要实现 ``Driver`` 接口（见 ``docs/DRIVER.md``）。

## 设计要点

1. **不缓存元素 ID** —— UI 树每次重读，ID 会变
2. **严格线程隔离** —— 只认目标面板的元素，避免读到浏览器其他部分
3. **权威完毕判据** —— 消息下方出现动作按钮排，而不是猜「还在不在生成」
4. **注入式驱动** —— 本模块不直接依赖任何 UI 框架，driver 由外部传入

## 快速开始

```python
from little_saddle import Bridge, PanelParser

bridge = Bridge(driver=my_driver, state_dir=".saddle-state")
if bridge.wait_idle():
    snap = bridge.snapshot()
    for msg in PanelParser.split_conversation(snap.texts):
        print(msg.sender, msg.text[:80])
```

详见 README。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

__version__ = "0.1.0"

# ============================================================ 常量

#: 默认线程 ID 前缀（chatgpt.com 侧栏）。仅作首选提示，实际以输入框为准。
DEFAULT_THREAD_PREFIX = ""

#: 输入框的无障碍名称（多语言）
INPUT_NAMES = (
    "询问 ChatGPT",
    "Chat with ChatGPT",
    "Message ChatGPT",
    "Ask ChatGPT",
)

#: 发送按钮名
SEND_BTN = "发送"
SEND_BTN_NAMES = ("发送", "Send")

#: 停止按钮名（用于判断是否在生成）
STOP_BTN_NAMES = ("停止生成", "停止响应", "Stop generating", "Stop")

#: ★ 输出完毕的权威判据：
#:
#: 这一轮输出完毕后，消息下方会出现一排动作按钮
#: （复制 / 点赞踩 / 朗读 / 分享 / 更多操作）。
#: 出现这一排 = 本轮结束。
#:
#: 这比「停止生成按钮消失」可靠 —— 后者可能属于别的页面或别的会话。
COMPLETE_ACTIONS = (
    "复制", "朗读", "分享", "更多操作",
    "Copy", "Read aloud", "Share", "More actions",
)

#: 至少出现这么多个不同类别的动作按钮，才算这一排齐了
COMPLETE_MIN_ACTIONS = 3


# ============================================================ 数据结构

@dataclass
class PanelSnapshot:
    """一次面板快照。"""
    thread_prefix: str = ""
    input_id: str = ""
    input_value: str = ""
    send_btn_id: str = ""
    generating: bool = False
    texts: list = field(default_factory=list)
    #: 本线程内出现的消息动作按钮名
    action_buttons: list = field(default_factory=list)
    captured_at: str = ""

    @property
    def latest_texts(self) -> list:
        return self.texts[-20:]

    def joined(self, n: int = 20) -> str:
        return "\n".join(self.texts[-n:])

    @property
    def complete(self) -> bool:
        """本轮是否已输出完毕。

        判据：消息下方出现一排动作按钮（至少 ``COMPLETE_MIN_ACTIONS`` 类）。
        """
        kinds = {n for n in self.action_buttons if n in COMPLETE_ACTIONS}
        return len(kinds) >= COMPLETE_MIN_ACTIONS


@dataclass
class Message:
    """一条从面板读出的消息。"""
    sender: str          # "assistant" | "user" | "unknown"
    text: str
    hash: str = ""

    def __post_init__(self) -> None:
        if not self.hash:
            self.hash = hashlib.sha256(
                self.text.encode("utf-8", "replace")).hexdigest()[:16]


@dataclass
class Order:
    """从消息中解析出的工单 / 任务。"""
    order_id: str = ""
    title: str = ""
    body: str = ""
    raw: str = ""
    parsed: bool = False


# ============================================================ 解析器

class PanelParser:
    """把可访问性树文本解析成结构化快照。

    只做纯文本处理，不依赖任何 UI 框架，便于单元测试。
    """

    #: 说话人分隔标记（用户先说 / 助手先说）
    USER_MARKERS = ("你说：", "你说:", "You said:", "You said :")
    ASSISTANT_MARKERS = ("ChatGPT 说：", "ChatGPT 说:", "ChatGPT said:",
                         "Assistant said:")

    @classmethod
    def parse(cls, tree_text: str, input_names: tuple = INPUT_NAMES) -> PanelSnapshot:
        """解析一次可访问性树快照。"""
        snap = PanelSnapshot(captured_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        lines = tree_text.split("\n")

        # 1 找输入框
        for line in lines:
            m = re.match(r"^\s*-\s*\[([0-9/]+)\]\s+Edit\b", line)
            if not m:
                continue
            if not any(n in line for n in input_names):
                continue
            snap.input_id = m.group(1)
            # 输入框行有两种形态：
            #   Edit valueWritable=true "询问 ChatGPT" = "值" patterns=[...]
            #   Edit focused valueWritable=true "询问 ChatGPT" = "值" selection=[..] patterns=[..]
            # `]` 与 `=` 之间可能还有属性，不能用 \]\s*= 锚定。
            vm = re.search(r'"[^"]*"\s*=\s*"(.*?)"\s*(?:selection=|patterns=|$)',
                           line.rstrip())
            if vm:
                snap.input_value = vm.group(1)
            parts = snap.input_id.split("/")
            snap.thread_prefix = "/".join(parts[:-1]) + "/"
            break

        # 2 找按钮（严格限定在目标线程内）
        #
        # 教训：不做线程隔离会读到浏览器其他标签页/其他应用的按钮。
        # 曾出现「停止生成」属于另一个应用，导致永远判定「在生成」。
        prefix = snap.thread_prefix
        for line in lines:
            m = re.match(r"^\s*-\s*\[([0-9/]+)\]\s+(Button|Toggle)\b", line)
            if not m:
                continue
            bid = m.group(1)
            if prefix and not bid.startswith(prefix):
                continue

            bname = (re.search(r'(?:Button|Toggle)[^"]*"([^"]*)"', line)
                     or [None, ""])[1]

            if any(f'"{s}"' in line for s in STOP_BTN_NAMES):
                snap.generating = True
            if any(f'"{s}"' in line for s in SEND_BTN_NAMES):
                snap.send_btn_id = bid
            if bname in COMPLETE_ACTIONS:
                snap.action_buttons.append(bname)

        # 3 收文本
        #
        # 可访问性树里 Text 节点有多种形态，属性顺序不固定：
        #   Text "名字" patterns=[...]
        #   Text selectionWritable=true "名字" = "值" selection=unavailable patterns=[...]
        #   Text focused valueWritable=false "名字" = "值" selection=[0,0] patterns=[...]
        #
        # 所以不能用 [^=]* （会在第一个 = 处断掉），也不能尾部锚定。
        TEXT_RE_VALUE = re.compile(
            r"\]\s+Text\b.*?\"(.*?)\"\s*=\s*\"(.*?)\"\s*(?:selection=|patterns=|$)")
        TEXT_RE_NAME = re.compile(
            r"\]\s+Text\b.*?\"(.*?)\"\s*(?:selection=|patterns=|$)")
        for line in lines:
            if not prefix or prefix not in line:
                continue
            if not re.search(r"\]\s+Text\b", line):
                continue
            line = line.rstrip()
            m = TEXT_RE_VALUE.search(line)
            if m:
                v = m.group(2)
                if v.strip() and v != "\\n":
                    snap.texts.append(v)
                continue
            m2 = TEXT_RE_NAME.search(line)
            if m2:
                v = m2.group(1)
                if v.strip() and v != "\\n":
                    snap.texts.append(v)

        return snap

    @classmethod
    def split_conversation(cls, texts: list) -> list:
        """把文本序列切成消息。

        面板把「你说：」「ChatGPT 说：」作为分隔标记。
        """
        out: list = []
        cur_sender = "unknown"
        buf: list = []

        def flush() -> None:
            if buf:
                txt = "\n".join(buf).strip()
                if txt:
                    out.append(Message(sender=cur_sender, text=txt))
                buf.clear()

        skip = ("即时", "最新一条回复", "Instant", "Latest reply")

        for t in texts:
            t = t.strip()
            if not t:
                continue
            if t in cls.USER_MARKERS:
                flush()
                cur_sender = "user"
                continue
            if t in cls.ASSISTANT_MARKERS:
                flush()
                cur_sender = "assistant"
                continue
            if t in skip:
                continue
            buf.append(t)
        flush()
        return out

    @classmethod
    def latest_from_assistant(cls, texts: list):
        """取助手最后一条消息。"""
        for m in reversed(cls.split_conversation(texts)):
            if m.sender == "assistant":
                return m
        return None
