# -*- coding: utf-8 -*-
"""little-saddle · 给无 API 的网页助手装一副马鞍。

```
   网页聊天助手（无 API、无文件权限）
              ↕  可访问性树
          little-saddle
              ↕
      你的 agent（能跑工具）
```

## 装

```bash
pip install little-saddle
```

零外部依赖，只用标准库。

## 用

```python
from little_saddle import Bridge, PanelParser

# 1 准备驱动（见 docs/DRIVER.md，Windows 下用 UI Automation）
bridge = Bridge(driver=my_driver, state_dir=".saddle")

# 2 等对方说完
if bridge.wait_idle(timeout=120):
    # 3 读
    for msg in bridge.read_messages():
        print(msg.sender, ":", msg.text[:60])

    # 4 找工单
    for order in bridge.read_orders():
        print(order.order_id, order.title)

    # 5 回
    bridge.send("收到，开始处理")
```

## 核心概念

:class:`PanelParser`
    把可访问性树文本解析成结构化快照。纯文本处理，可离线测试。

:class:`OrderDetector`
    判断一段话是不是「要我去做事」，并提取编号。

:class:`Bridge`
    有状态的通讯桥：读、等、写、发、去重。

## 为什么要用「动作按钮」判定输出完毕

助手说完话后，消息下方会出现一排动作按钮（复制/朗读/分享/更多操作）。
出现这一排 = 本轮结束。

不要用「停止生成按钮消失」判断 —— 那个按钮可能属于页面里别的会话，
用它判断会永远不准。这是踩过的坑，详见 docs/PITFALLS.md。

## 许可证

MIT
"""
from __future__ import annotations

from .bridge import Bridge, SendResult, make_dry_run_driver
from .detector import OrderDetector, ORDER_KEYWORDS, ORDER_MARKERS
from .parser import (COMPLETE_ACTIONS, COMPLETE_MIN_ACTIONS,
                     Message, Order, PanelParser, PanelSnapshot)

__version__ = "0.1.0"

__all__ = [
    "Bridge",
    "SendResult",
    "make_dry_run_driver",
    "PanelParser",
    "PanelSnapshot",
    "Message",
    "Order",
    "OrderDetector",
    "COMPLETE_ACTIONS",
    "COMPLETE_MIN_ACTIONS",
    "ORDER_KEYWORDS",
    "ORDER_MARKERS",
    "__version__",
]
