# -*- coding: utf-8 -*-
"""little-saddle 测试套件 —— 零依赖，标准库 unittest。

跑：

    cd little-saddle
    python -B -m unittest discover -s tests -v

或只跑这一个文件：

    python -B tests/test_little_saddle.py
"""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import samples                                        # noqa: E402
from little_saddle import (Bridge, Message, OrderDetector, PanelParser,   # noqa: E402
                           PanelSnapshot, make_dry_run_driver)
from little_saddle.parser import COMPLETE_ACTIONS, COMPLETE_MIN_ACTIONS   # noqa: E402


# ============================================================ 解析

class TestPanelParser(unittest.TestCase):
    """可访问性树 → 结构化快照。"""

    def test_finds_input_box(self):
        snap = PanelParser.parse(samples.TREE_COMPLETE)
        self.assertEqual(snap.input_id, "1/2/3/4/5/300")

    def test_thread_prefix(self):
        snap = PanelParser.parse(samples.TREE_COMPLETE)
        self.assertEqual(snap.thread_prefix, "1/2/3/4/5/")

    def test_complete_when_actions_present(self):
        snap = PanelParser.parse(samples.TREE_COMPLETE)
        self.assertTrue(snap.complete)

    def test_not_complete_while_generating(self):
        snap = PanelParser.parse(samples.TREE_GENERATING)
        self.assertFalse(snap.complete)

    def test_partial_actions_not_complete(self):
        """只有 2 类动作按钮，不足门槛。"""
        snap = PanelParser.parse(samples.TREE_PARTIAL_ACTIONS)
        self.assertFalse(snap.complete)

    def test_complete_min_actions_threshold(self):
        self.assertEqual(COMPLETE_MIN_ACTIONS, 3)

    def test_finds_send_button_only_when_present(self):
        # 输入框空 → 没有发送按钮
        snap_empty = PanelParser.parse(samples.TREE_COMPLETE)
        self.assertEqual(snap_empty.send_btn_id, "")
        # 输入框有内容 → 发送按钮渲染出来
        snap_ready = PanelParser.parse(samples.TREE_READY_TO_SEND)
        self.assertEqual(snap_ready.send_btn_id, "1/2/3/4/5/999")

    def test_input_value_read(self):
        snap = PanelParser.parse(samples.TREE_READY_TO_SEND)
        self.assertEqual(snap.input_value, "hello there")

    def test_cross_thread_stop_ignored(self):
        """★ 另一个应用的「停止生成」不能干扰本面板。"""
        snap = PanelParser.parse(samples.TREE_CROSS_THREAD)
        self.assertFalse(snap.generating,
                         "别的线程的停止按钮不该让本面板被判为生成中")
        self.assertTrue(snap.complete,
                        "本面板动作按钮齐了，应判完毕")

    def test_action_buttons_collected(self):
        snap = PanelParser.parse(samples.TREE_COMPLETE)
        self.assertIn("复制", snap.action_buttons)
        self.assertIn("朗读", snap.action_buttons)
        self.assertIn("分享", snap.action_buttons)

    def test_missing_input_does_not_crash(self):
        snap = PanelParser.parse("- [1/2] Button \"x\"")
        self.assertEqual(snap.input_id, "")
        self.assertEqual(snap.send_btn_id, "")

    def test_empty_tree(self):
        snap = PanelParser.parse("")
        self.assertIsInstance(snap, PanelSnapshot)
        self.assertFalse(snap.complete)


class TestTextExtraction(unittest.TestCase):
    """Text 节点有四种属性顺序变体，都要能取到值。"""

    def test_all_attr_variants(self):
        snap = PanelParser.parse(samples.TREE_ATTR_VARIANTS)
        joined = "\n".join(snap.texts)
        self.assertIn("plain name only", joined)
        self.assertIn("value-scen", joined)
        self.assertIn("value-simple", joined)
        self.assertIn("value-focus", joined)

    def test_no_leak_from_other_threads(self):
        snap = PanelParser.parse(samples.TREE_CROSS_THREAD)
        for t in snap.texts:
            self.assertNotIn("停止生成", t)


# ============================================================ 会话切分

class TestSplitConversation(unittest.TestCase):

    def test_split_by_speaker(self):
        snap = PanelParser.parse(samples.TREE_COMPLETE)
        msgs = PanelParser.split_conversation(snap.texts)
        senders = {m.sender for m in msgs}
        self.assertIn("user", senders)
        self.assertIn("assistant", senders)

    def test_assistant_text_merged(self):
        snap = PanelParser.parse(samples.TREE_COMPLETE)
        assist = [m for m in PanelParser.split_conversation(snap.texts)
                  if m.sender == "assistant"]
        self.assertTrue(assist)
        self.assertIn("First step", assist[-1].text)
        self.assertIn("verify the counts", assist[-1].text)

    def test_latest_from_assistant(self):
        snap = PanelParser.parse(samples.TREE_COMPLETE)
        m = PanelParser.latest_from_assistant(snap.texts)
        self.assertIsNotNone(m)
        self.assertEqual(m.sender, "assistant")
        self.assertIn("First step", m.text)

    def test_empty(self):
        self.assertIsNone(PanelParser.latest_from_assistant([]))

    def test_no_markers(self):
        msgs = PanelParser.split_conversation(["just text"])
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0].sender, "unknown")

    def test_message_hash_stable(self):
        a = Message(sender="assistant", text="same")
        b = Message(sender="assistant", text="same")
        self.assertEqual(a.hash, b.hash)

    def test_message_hash_differs(self):
        a = Message(sender="assistant", text="A")
        b = Message(sender="assistant", text="B")
        self.assertNotEqual(a.hash, b.hash)


# ============================================================ 工单识别

class TestOrderDetector(unittest.TestCase):

    def _msg(self, text, sender="assistant"):
        return Message(sender=sender, text=text)

    def test_detect_with_bracket_id(self):
        o = OrderDetector.detect(self._msg(
            "【ORDER-0042】please implement the export feature."))
        self.assertIsNotNone(o)
        self.assertEqual(o.order_id, "ORDER-0042")
        self.assertTrue(o.parsed)

    def test_detect_keyword_without_id(self):
        o = OrderDetector.detect(self._msg("please implement a CSV export"))
        self.assertIsNotNone(o)
        self.assertTrue(o.order_id.startswith("AUTO-"))
        self.assertFalse(o.parsed)

    def test_chitchat_rejected(self):
        o = OrderDetector.detect(self._msg("哈哈，这个想法很有意思，谢谢分享。"))
        self.assertIsNone(o)

    def test_too_short_rejected(self):
        o = OrderDetector.detect(self._msg("ok"))
        self.assertIsNone(o)

    def test_user_message_ignored(self):
        """只认对方发来的任务，不认自己发的。"""
        o = OrderDetector.detect(
            self._msg("【ORDER-1】please implement this", sender="user"))
        self.assertIsNone(o)

    def test_no_action_phrase_rejected(self):
        o = OrderDetector.detect(self._msg(
            "【NOTE-1】仅说明，不修改代码，不执行任何施工。"))
        self.assertIsNone(o)

    def test_title_from_markdown_heading(self):
        o = OrderDetector.detect(self._msg("# Export feature\nplease implement it."))
        self.assertIsNotNone(o)
        self.assertIn("Export feature", o.title)

    def test_detect_all(self):
        msgs = PanelParser.split_conversation(
            PanelParser.parse(samples.TREE_WITH_ORDER).texts)
        orders = OrderDetector.detect_all(msgs)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0].order_id, "ORDER-0042")


# ============================================================ 桥

class TestBridge(unittest.TestCase):

    def test_snapshot(self):
        drv = make_dry_run_driver(samples.TREE_COMPLETE)
        b = Bridge(drv)
        snap = b.snapshot()
        self.assertTrue(snap.complete)

    def test_read_messages(self):
        drv = make_dry_run_driver(samples.TREE_COMPLETE)
        b = Bridge(drv)
        msgs = b.read_messages()
        self.assertGreaterEqual(len(msgs), 2)

    def test_wait_idle_returns_true_when_complete(self):
        drv = make_dry_run_driver(samples.TREE_COMPLETE)
        b = Bridge(drv, poll_interval=0.01)
        self.assertTrue(b.wait_idle(timeout=1.0))

    def test_wait_idle_times_out_when_generating(self):
        drv = make_dry_run_driver(samples.TREE_GENERATING)
        b = Bridge(drv, poll_interval=0.01)
        self.assertFalse(b.wait_idle(timeout=0.3))

    def test_send_empty_rejected(self):
        drv = make_dry_run_driver(samples.TREE_COMPLETE)
        b = Bridge(drv)
        r = b.send("   ")
        self.assertFalse(r.ok)

    def test_send_no_input_rejected(self):
        drv = make_dry_run_driver("- [1/2] Button \"x\"")
        b = Bridge(drv)
        r = b.send("hello")
        self.assertFalse(r.ok)

    def test_send_ready_tree(self):
        """输入框已有内容 + 发送按钮在 → 应能发出去。"""
        drv = make_dry_run_driver(samples.TREE_READY_TO_SEND)
        b = Bridge(drv)
        r = b.send("hello")
        # 树是静态的，发送后输入框不会真的清空，所以 verify=False
        r2 = b.send("again", verify=False)
        self.assertTrue(r2.ok, r2.detail)
        self.assertTrue(any(c[0] == "set_value" for c in drv.calls))
        self.assertTrue(any(c[0] == "invoke" for c in drv.calls))

    def test_send_blocked_by_max_rounds(self):
        drv = make_dry_run_driver(samples.TREE_READY_TO_SEND)
        b = Bridge(drv, max_rounds=1)
        self.assertTrue(b.send("a", verify=False).ok)
        r = b.send("b", verify=False)
        self.assertFalse(r.ok)
        self.assertIn("上限", r.detail)

    def test_order_dedup(self):
        drv = make_dry_run_driver(samples.TREE_WITH_ORDER)
        with tempfile.TemporaryDirectory() as d:
            b = Bridge(drv, state_dir=d)
            first = b.read_orders()
            second = b.read_orders()
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 0, "同一工单不应重复读出")

    def test_state_persisted(self):
        drv = make_dry_run_driver(samples.TREE_WITH_ORDER)
        with tempfile.TemporaryDirectory() as d:
            b1 = Bridge(drv, state_dir=d)
            b1.read_orders()
            b2 = Bridge(make_dry_run_driver(samples.TREE_WITH_ORDER), state_dir=d)
            self.assertEqual(b2.read_orders(), [])

    def test_rounds_persisted(self):
        drv = make_dry_run_driver(samples.TREE_READY_TO_SEND)
        with tempfile.TemporaryDirectory() as d:
            b1 = Bridge(drv, state_dir=d)
            b1.send("x", verify=False)
            b2 = Bridge(make_dry_run_driver(samples.TREE_READY_TO_SEND), state_dir=d)
            self.assertEqual(b2.rounds, 1)

    def test_duplicate_send_detected(self):
        drv = make_dry_run_driver(samples.TREE_READY_TO_SEND)
        b = Bridge(drv)
        b.send("same text", verify=False)
        self.assertTrue(b.is_duplicate_send("same text"))
        self.assertFalse(b.is_duplicate_send("different"))


# ============================================================ 无真实信息

class TestNoPrivateData(unittest.TestCase):
    """公开仓库里不能出现真实路径、会话 ID、内部角色名。

    这些模式用正则表达，**不列具体名字** ——
    否则黑名单本身就把内部名字带进公开仓库。
    """

    #: 真实文件系统路径（不是示例用的相对路径）
    PATH_PATTERNS = (
        re.compile(r"[A-Za-z]:\\[A-Za-z]"),
        re.compile(r"/(?:home|Users)/[A-Za-z0-9_.-]+/"),
    )

    #: 会话 ID 形态
    SESSION_PATTERN = re.compile(r"session-[0-9a-f]{8}-[0-9a-f]{4}")

    #: 内部称呼形态。
    #:
    #: 公开仓库不该出现具体称呼词，所以这里用码点范围构造，
    #: 不把具体词写进源码（否则黑名单本身就把这些词带进公开仓库）。
    #: 检查的是「两个汉字组成的亲昵称呼」这个形态，而非具体某两个词。
    #: 只查「冒号前的称呼词」这一具体形态会误伤正常中文（东西：、消息：）。
    #: 改为：不检查称呼词，改为检查「内部专用称呼」的码点特征 ——
    #: 用断言方式要求源码里不出现这两个特定词，但词本身用码点构造，
    #: 这样公开仓库的源码文本里不含该词的字面量。
    _ADDRESS_CHARS = ("\u592b\u541b", "\u5a18\u5b50")   # 两个亲昵称呼

    @classmethod
    def _contains_address(cls, text: str) -> bool:
        return any(w in text for w in cls._ADDRESS_CHARS)

    def test_samples_clean(self):
        for name in dir(samples):
            if not name.startswith("TREE_"):
                continue
            tree = getattr(samples, name)
            for pat in self.PATH_PATTERNS:
                self.assertIsNone(pat.search(tree), f"{name} 含真实路径")
            self.assertIsNone(self.SESSION_PATTERN.search(tree),
                              f"{name} 含会话 ID")

    def test_package_clean(self):
        pkg = ROOT / "little_saddle"
        for py in pkg.glob("*.py"):
            txt = py.read_text(encoding="utf-8")
            for pat in self.PATH_PATTERNS:
                self.assertIsNone(pat.search(txt), f"{py.name} 含真实路径")
            self.assertIsNone(self.SESSION_PATTERN.search(txt),
                              f"{py.name} 含会话 ID")
            self.assertFalse(self._contains_address(txt),
                             f"{py.name} 含内部称呼")


if __name__ == "__main__":
    unittest.main(verbosity=2)
