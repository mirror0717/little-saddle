# -*- coding: utf-8 -*-
"""little-saddle 测试样本 —— 真实可访问性树片段。

这些片段来自实际运行（已裁剪掉个人信息、路径、会话 ID），
保留结构特征，用于回归测试。

**不要在这些样本里放真实内容。** 如果要从真实树里取样本：
  - 去掉 URL、标签页 ID、session id
  - 去掉对话正文，替换成占位文字
  - 保留元素结构、类型、属性顺序
"""

# ============================================================ 完整对话树

#: 正常状态：输入框空、动作按钮齐（= 输出完毕）
TREE_COMPLETE = """
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/100] Text "Alex" patterns=["ScrollItem"]
    - [1/2/3/4/5/101] Text "你说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/102] Text "Walk me through the plan." = "Walk me through the plan." patterns=["ScrollItem"]
    - [1/2/3/4/5/103] Text "ChatGPT 说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/104] Text "Sure. First step is to read the log." = "Sure. First step is to read the log." patterns=["ScrollItem"]
    - [1/2/3/4/5/105] Text "Then we verify the counts." = "Then we verify the counts." patterns=["ScrollItem"]
    - [1/2/3/4/5/200] Button "复制" patterns=["Invoke"]
    - [1/2/3/4/5/201] Button "朗读" patterns=["Invoke"]
    - [1/2/3/4/5/202] Button "分享" patterns=["Invoke"]
    - [1/2/3/4/5/203] Button "更多操作" patterns=["ExpandCollapse"]
    - [1/2/3/4/5/300] Edit valueWritable=true selectionWritable=true "询问 ChatGPT" = "\\n" patterns=["Value"]
"""

#: 生成中：没有动作按钮，输入框有换行
TREE_GENERATING = """
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/101] Text "你说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/102] Text "What next?" = "What next?" patterns=["ScrollItem"]
    - [1/2/3/4/5/103] Text "ChatGPT 说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/104] Text "Let me think abou" = "Let me think abou" patterns=["ScrollItem"]
    - [1/2/3/4/5/300] Edit valueWritable=true "询问 ChatGPT" = "\\n" patterns=["Value"]
"""

#: 只有 2 类动作按钮 —— 不足 3 类，不算完毕
TREE_PARTIAL_ACTIONS = """
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/103] Text "ChatGPT 说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/104] Text "Almost done" = "Almost done" patterns=["ScrollItem"]
    - [1/2/3/4/5/200] Button "复制" patterns=["Invoke"]
    - [1/2/3/4/5/201] Button "朗读" patterns=["Invoke"]
    - [1/2/3/4/5/300] Edit valueWritable=true "询问 ChatGPT" = "\\n" patterns=["Value"]
"""

#: 输入框已写入文字 → 发送按钮才渲染出来
TREE_READY_TO_SEND = """
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/200] Button "复制" patterns=["Invoke"]
    - [1/2/3/4/5/201] Button "朗读" patterns=["Invoke"]
    - [1/2/3/4/5/202] Button "分享" patterns=["Invoke"]
    - [1/2/3/4/5/203] Button "更多操作" patterns=["Invoke"]
    - [1/2/3/4/5/999] Button "发送" patterns=["Invoke"]
    - [1/2/3/4/5/300] Edit focused valueWritable=true "询问 ChatGPT" = "hello there" patterns=["Value"]
"""

#: ★ 跨线程陷阱：另一个应用里有「停止生成」，不能干扰本面板判断
TREE_CROSS_THREAD = """
- [9/8/7/6/5/999] Button "停止生成" patterns=["Invoke"]
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/103] Text "ChatGPT 说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/104] Text "Answer complete." = "Answer complete." patterns=["ScrollItem"]
    - [1/2/3/4/5/200] Button "复制" patterns=["Invoke"]
    - [1/2/3/4/5/201] Button "朗读" patterns=["Invoke"]
    - [1/2/3/4/5/202] Button "分享" patterns=["Invoke"]
    - [1/2/3/4/5/203] Button "更多操作" patterns=["Invoke"]
    - [1/2/3/4/5/300] Edit valueWritable=true "询问 ChatGPT" = "\\n" patterns=["Value"]
"""

#: 含工单的消息
TREE_WITH_ORDER = """
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/103] Text "ChatGPT 说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/104] Text "【ORDER-0042】请把导出功能实现出来，不要动别的模块。" = "【ORDER-0042】请把导出功能实现出来，不要动别的模块。" patterns=["ScrollItem"]
    - [1/2/3/4/5/200] Button "复制" patterns=["Invoke"]
    - [1/2/3/4/5/201] Button "朗读" patterns=["Invoke"]
    - [1/2/3/4/5/202] Button "分享" patterns=["Invoke"]
    - [1/2/3/4/5/203] Button "更多操作" patterns=["Invoke"]
    - [1/2/3/4/5/300] Edit valueWritable=true "询问 ChatGPT" = "\\n" patterns=["Value"]
"""

#: 闲聊，不是工单
TREE_CHITCHAT = """
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/103] Text "ChatGPT 说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/104] Text "哈哈，这个想法很有意思，谢谢分享。" = "哈哈，这个想法很有意思，谢谢分享。" patterns=["ScrollItem"]
    - [1/2/3/4/5/200] Button "复制" patterns=["Invoke"]
    - [1/2/3/4/5/201] Button "朗读" patterns=["Invoke"]
    - [1/2/3/4/5/202] Button "分享" patterns=["Invoke"]
    - [1/2/3/4/5/300] Edit valueWritable=true "询问 ChatGPT" = "\\n" patterns=["Value"]
"""

#: 明确说「不做事」
TREE_NO_ACTION = """
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/103] Text "ChatGPT 说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/104] Text "【NOTE-1】仅是说明，不修改代码，不执行任何施工。" = "【NOTE-1】仅是说明，不修改代码，不执行任何施工。" patterns=["ScrollItem"]
    - [1/2/3/4/5/200] Button "复制" patterns=["Invoke"]
    - [1/2/3/4/5/201] Button "朗读" patterns=["Invoke"]
    - [1/2/3/4/5/202] Button "分享" patterns=["Invoke"]
    - [1/2/3/4/5/300] Edit valueWritable=true "询问 ChatGPT" = "\\n" patterns=["Value"]
"""

#: Text 节点属性顺序变体（真实树里出现过的四种形态）
TREE_ATTR_VARIANTS = """
- [1/2/3] Window "Chat Page"
  - [1/2/3/4/5] Document focused "Chat"
    - [1/2/3/4/5/103] Text "ChatGPT 说：" patterns=["ScrollItem"]
    - [1/2/3/4/5/104] Text "plain name only" patterns=["ScrollItem"]
    - [1/2/3/4/5/105] Text selectionWritable=true "named with sel" = "value-scen" selection=unavailable patterns=["ScrollItem"]
    - [1/2/3/4/5/106] Text "simple" = "value-simple" patterns=["ScrollItem"]
    - [1/2/3/4/5/107] Text focused valueWritable=false "focused" = "value-focus" selection=[0,0] patterns=["ScrollItem"]
    - [1/2/3/4/5/300] Edit valueWritable=true "询问 ChatGPT" = "\\n" patterns=["Value"]
"""

ALL_TREES = {
    "complete": TREE_COMPLETE,
    "generating": TREE_GENERATING,
    "partial": TREE_PARTIAL_ACTIONS,
    "ready_to_send": TREE_READY_TO_SEND,
    "cross_thread": TREE_CROSS_THREAD,
    "with_order": TREE_WITH_ORDER,
    "chitchat": TREE_CHITCHAT,
    "no_action": TREE_NO_ACTION,
    "attr_variants": TREE_ATTR_VARIANTS,
}
