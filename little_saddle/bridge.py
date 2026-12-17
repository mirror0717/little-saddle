# -*- coding: utf-8 -*-
"""little_saddle · 通讯桥。

## 它做什么

把「读面板 → 判断完毕 → 写输入框 → 点发送 → 读回复」这一串动作，
封装成有状态、可重试、能去重的对象。

## 为什么需要它而不直接调 UI

因为**页面会变**。元素 ID 每次刷新都变，输入框空的时候发送按钮不存在，
助手还在生成时不能发。这些时序问题不该让每个使用者各写一遍。

## 驱动注入

本模块不直接依赖任何 UI 框架。你传入一个 ``Driver``：

```python
class Driver:
    def read_tree(self) -> str: ...           # 返回可访问性树文本
    def set_value(self, element_id, value): ...  # 写输入框
    def invoke(self, element_id): ...            # 点按钮
```

Windows + UI Automation 的参考实现见 ``docs/DRIVER.md``。

## 使用

```python
from little_saddle import Bridge

bridge = Bridge(driver=my_driver, state_dir=".saddle")

# 等对方输出完毕（动作按钮出现）
if bridge.wait_idle(timeout=120):
    msgs = bridge.read_messages()
    for m in msgs[-3:]:
        print(m.sender, m.text[:60])

# 发一条消息
ok, detail = bridge.send("hello")
```

## 状态持久化

``state_dir`` 里存两个东西：

```
bridge-state.json   已处理消息的哈希 + 轮次计数
```

用途是**去重**：同一段文本不会被当成两条新消息处理两遍。
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

from .detector import OrderDetector
from .parser import (COMPLETE_ACTIONS, COMPLETE_MIN_ACTIONS, INPUT_NAMES,
                     Message, Order, PanelParser, PanelSnapshot)


# ============================================================ 结果

@dataclass
class SendResult:
    """一次发送的结果。"""
    ok: bool
    detail: str = ""
    chars: int = 0
    attempts: int = 0


# ============================================================ 桥

class Bridge:
    """面板通讯桥。

    参数
    ----
    driver
        驱动对象，需实现 ``read_tree()`` / ``set_value(id, v)`` / ``invoke(id)``。
    state_dir
        状态目录。给 ``None`` 则不持久化（仅单次使用）。
    max_rounds
        最多发送多少条。防止两边无限互相唤醒。
    poll_interval
        等待时的轮询间隔（秒）。
    """

    def __init__(self, driver, state_dir=None, max_rounds: int = 20,
                 poll_interval: float = 2.0):
        self.driver = driver
        self.state_dir = Path(state_dir) if state_dir else None
        self.max_rounds = max_rounds
        self.poll_interval = poll_interval

        self.parser = PanelParser
        self.detector = OrderDetector

        self._seen: set[str] = set()
        self._rounds = 0
        self._sent_hashes: list[str] = []

        if self.state_dir:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            self._load_state()

    # ------------------------------------------------ 状态

    def _state_file(self):
        return (self.state_dir / "bridge-state.json") if self.state_dir else None

    def _load_state(self) -> None:
        f = self._state_file()
        if not f or not f.is_file():
            return
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            self._seen = set(d.get("seen") or [])
            self._rounds = int(d.get("rounds") or 0)
            self._sent_hashes = list(d.get("sent_hashes") or [])
        except Exception:      # noqa: BLE001
            pass

    def _save_state(self) -> None:
        f = self._state_file()
        if not f:
            return
        try:
            f.write_text(json.dumps({
                "seen": sorted(self._seen)[-1000:],
                "sent_hashes": self._sent_hashes[-200:],
                "rounds": self._rounds,
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:      # noqa: BLE001
            pass

    @property
    def rounds(self) -> int:
        return self._rounds

    # ------------------------------------------------ 读

    def snapshot(self) -> PanelSnapshot:
        """读一次面板快照。"""
        return self.parser.parse(self.driver.read_tree())

    def read_messages(self) -> list[Message]:
        """读全部消息（已切分说话人）。"""
        return self.parser.split_conversation(self.snapshot().texts)

    def latest_message(self):
        """读最后一条助手消息。"""
        snap = self.snapshot()
        return self.parser.latest_from_assistant(snap.texts)

    def read_orders(self) -> list[Order]:
        """读出**未处理过的**工单。

        用消息内容哈希去重：同一段文本只返回一次。
        """
        out: list[Order] = []
        for msg in self.read_messages():
            if msg.hash in self._seen:
                continue
            order = self.detector.detect(msg)
            if order is None:
                continue
            self._seen.add(msg.hash)
            out.append(order)
        if out:
            self._save_state()
        return out

    # ------------------------------------------------ 等

    def wait_idle(self, timeout: float = 120.0) -> bool:
        """等对方输出完毕。

        主判据：消息下方出现动作按钮排（见 ``parser.COMPLETE_ACTIONS``）。

        这条判据比「停止生成按钮消失」可靠：后者可能属于页面里别的会话，
        用它判断会永远不准。详见 docs/PITFALLS.md。

        返回 True 表示已完毕；False 表示超时。
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if self.snapshot().complete:
                    return True
            except Exception:      # noqa: BLE001
                pass
            time.sleep(self.poll_interval)
        return False

    # ------------------------------------------------ 写

    def send(self, text: str, verify: bool = True,
             max_wait_complete: float = 10.0) -> SendResult:
        """发一条消息。

        流程（顺序不能换）：

            1  读快照，确认没有正在生成
            2  写输入框
            3  重读快照，**重新找发送按钮**（ID 会变；空输入框时按钮不渲染）
            4  点发送
            5  可选：确认输入框已清空

        返回 :class:`SendResult`。
        """
        if not (text or "").strip():
            return SendResult(False, "内容为空")

        if self._rounds >= self.max_rounds:
            return SendResult(False, f"已达轮次上限 {self.max_rounds}")

        # 1 确认状态
        snap = self.snapshot()
        if not snap.input_id:
            return SendResult(False, "未找到输入框（面板可能未打开）")
        if snap.generating:
            # 等它生成完，而不是直接失败
            if not self.wait_idle(timeout=max_wait_complete):
                return SendResult(False, "对方正在生成，且等待超时")

        # 2 写值
        self.driver.set_value(snap.input_id, text)

        # 3 等发送按钮出现（惰性渲染）
        send_btn = ""
        for _ in range(12):
            time.sleep(0.25)
            snap2 = self.snapshot()
            if snap2.send_btn_id:
                send_btn = snap2.send_btn_id
                break
        if not send_btn:
            return SendResult(False, "未找到发送按钮（输入框可能未写入成功）")

        # 4 点发送
        self.driver.invoke(send_btn)
        time.sleep(0.5)

        # 5 校验
        if verify:
            snap3 = self.snapshot()
            if snap3.input_value.strip():
                return SendResult(False, "发送后输入框未清空")

        self._rounds += 1
        h = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]
        self._sent_hashes.append(h)
        self._save_state()

        return SendResult(True, "已发送", len(text), self._rounds)

    # ------------------------------------------------ 组合

    def reply_last_order(self, text: str) -> SendResult:
        """给最后一条工单回一条消息（便捷方法）。"""
        return self.send(text)

    def is_duplicate_send(self, text: str) -> bool:
        """这段文本之前是否发过（防止重复发送）。"""
        h = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]
        return h in self._sent_hashes


# ============================================================ 便捷构造

def make_dry_run_driver(tree_text: str):
    """构造一个只读的假驱动，用于测试与文档示例。

    它会记录 set_value / invoke 调用，但不碰任何真实界面。
    """

    class DryRunDriver:
        def __init__(self, tree: str):
            self.tree = tree
            self.calls: list[tuple[str, ...]] = []

        def read_tree(self) -> str:
            return self.tree

        def set_value(self, element_id: str, value: str) -> None:
            self.calls.append(("set_value", element_id, value))

        def invoke(self, element_id: str) -> None:
            self.calls.append(("invoke", element_id))

    return DryRunDriver(tree_text)
