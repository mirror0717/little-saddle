# little-saddle

> 给没有 API 的网页聊天助手装一副马鞍。

[English](README.md) | **中文**

---

## 它是什么

有些聊天助手活在网页里。没有 API、没有文件系统权限、够不到你的代码。
你只能往它的输入框里打字，然后读屏幕上出现的东西。

**little-saddle** 把这件事做得干净一点：

```
    网页聊天助手  （无 API、无文件权限）
              ↕  可访问性树
          little-saddle
              ↕
        你的 agent  （能跑工具）
```

它读取助手的输出、判断对方说完了没有、把消息发进去，
并且做去重，保证同一段话不会被处理两遍。

零外部依赖，只用标准库。

## 为什么不用 OCR

可访问性树是结构化文本，OCR 是像素。

```
                可访问性树             屏幕 OCR
    准确度      精确                   取决于渲染效果
    代码块      原样保留               经常被拆坏
    元素 ID     有，可直接操作          没有
    多语言      跟随应用 locale        每种语言要单独模型
```

目标应用如果暴露了可访问性树，就用可访问性树。little-saddle 建立在这个前提上。

## 安装

```bash
pip install little-saddle
```

需要 Python 3.9+。

## 快速开始

你需要提供一个 **driver** —— 一个很小的对象，负责跟目标界面打交道。
写法见 [docs/DRIVER.md](docs/DRIVER.md)。

```python
from little_saddle import Bridge

bridge = Bridge(driver=my_driver, state_dir=".saddle")

# 1 等对方写完
if bridge.wait_idle(timeout=120):
    # 2 读对话
    for msg in bridge.read_messages():
        print(f"{msg.sender}: {msg.text[:60]}")

    # 3 找任务
    for order in bridge.read_orders():
        print(f"工单 {order.order_id}: {order.title}")

    # 4 回一句
    result = bridge.send("收到，现在开始。")
    print(result.ok, result.detail)
```

## 三个核心概念

### `PanelParser`

把可访问性树的原始文本解析成结构化快照。
纯文本处理，可以离线测试，不需要界面。

```python
snap = PanelParser.parse(tree_text)
snap.complete        # 对方说完了吗
snap.input_value     # 输入框里有什么
snap.send_btn_id     # 发送按钮的元素 id（未渲染时为空）
snap.action_buttons  # 出现了哪些消息动作按钮
```

### `OrderDetector`

判断一段话是「要我去做事的任务」还是闲聊，并提取编号。

```python
order = OrderDetector.detect(message)
if order:
    print(order.order_id, order.title, order.parsed)
```

**它刻意保守：宁可漏判一个任务，也不要对着一句寒暄开工。**
`parsed=False` 表示「像任务但没有明确编号」，这类应该先跟人确认。

### `Bridge`

把读 / 等 / 写 / 发 这一串动作封装成有状态对象。

```python
bridge.snapshot()          # 读一次
bridge.read_messages()     # 解析后的对话
bridge.read_orders()       # 只返回新任务（已去重）
bridge.wait_idle()         # 阻塞直到对方说完
bridge.send(text)          # 发一条
```

## 两条踩过坑才明白的规则

### 一、判断「说完了」看动作按钮排，不要看「停止生成按钮消失」

聊天助手说完一轮之后，消息下方会出现一排动作按钮
（复制 / 朗读 / 分享 / 更多操作）。**出现这一排 = 本轮结束。**

**不要**用「停止生成按钮不见了」来判断。
桌面应用里屏幕上可能同时有好几个会话，
那个停止按钮可能属于你看的那个面板之外的另一处。
我们先按那个思路写过一版，**从来没准过**。

```python
snap.complete    # 出现 >= 3 类不同动作按钮时为 True
```

完整经过见 [docs/PITFALLS.md](docs/PITFALLS.md)。

### 二、发送按钮是惰性渲染的

输入框为空的时候，聊天界面通常**根本不渲染**发送按钮。
只有写了字，按钮才出现。

所以顺序必须是：

```
写值  →  重读树  →  找发送按钮  →  点击
```

不能先找按钮。

`Bridge.send()` 已经替你处理了。

## 代码结构

```
little_saddle/
    parser.py      树文本 -> PanelSnapshot，会话切分
    detector.py    消息 -> Order（这是不是任务）
    bridge.py      有状态的读/等/写/发，含去重
```

包本身不 import 任何 UI 框架。所有平台相关的东西都在你传入的 driver 里。

## 已知限制

| # | 限制 |
|---|---|
| 1 | 只在 Windows + UI Automation 上做过端到端验证 |
| 2 | 元素 id 每次重渲染都会变 —— 不要缓存，每次重读 |
| 3 | 完成判定假设可访问性树里存在动作按钮排；渲染方式不同的客户端需要自定义规则 |
| 4 | `send()` 通过检查输入框是否清空来校验；重渲染很慢的客户端可能需要 `verify=False` |
| 5 | 读取基于快照：超长对话可能超过树的深度/元素上限而被截断 |
| 6 | 不支持流式读取 —— 拿到的是说完之后的结果，不是过程中的增量 |
| 7 | 去重基于内容哈希；两条内容完全相同的真实消息会被合并 |

**未验证：** macOS / Linux 的可访问性后端、除已测之外的其他 Electron 应用、
非中文界面（标记字符串可配置，但未测）。

## 测试

```bash
python -B -m unittest discover -s tests -v
```

43 个测试，无网络、不需要界面 —— 全部跑在
`tests/samples.py` 里录制的可访问性树样本上。

## 文档

- [docs/DRIVER.md](docs/DRIVER.md) —— 怎么写 driver
- [docs/PITFALLS.md](docs/PITFALLS.md) —— 我们踩过的坑，以及原因
- [examples/](examples/) —— 可直接运行的例子，含 dry-run driver

## 许可证

MIT —— 见 [LICENSE](LICENSE)。

## 参与

欢迎 issue 和 PR。如果你要给新平台加 driver，
请一并附上录制的树样本（去掉个人信息），这样测试能覆盖它。

**提交样本时请删除：URL、标签页 id、会话 id、以及所有对话正文。
只保留结构。**
