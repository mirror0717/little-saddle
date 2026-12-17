# -*- coding: utf-8 -*-
"""Example 3 — reply loop with de-duplication, offline.

Shows the full cycle:

    wait for the assistant to finish
      -> read new tasks
      -> reply
      -> make sure the same task is not handled twice

Run:

    python -B examples/03_reply_loop.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from samples import TREE_READY_TO_SEND, TREE_WITH_ORDER   # noqa: E402
from little_saddle import Bridge, make_dry_run_driver     # noqa: E402


class ScriptedDriver:
    """A driver that serves a sequence of trees, then repeats the last one.

    This is how you would simulate a real conversation in a test:
    each step returns the tree as it would look at that moment.
    """

    def __init__(self, trees, calls: list | None = None):
        self._trees = list(trees)
        self._i = 0
        self.calls = calls if calls is not None else []

    def read_tree(self) -> str:
        t = self._trees[min(self._i, len(self._trees) - 1)]
        self._i += 1
        return t

    def set_value(self, element_id: str, value: str) -> None:
        self.calls.append(("set_value", element_id, value))

    def invoke(self, element_id: str) -> None:
        self.calls.append(("invoke", element_id))


def main() -> int:
    print("=" * 66)
    print("Reply loop")
    print("=" * 66)
    print()

    # The assistant finishes writing, then the input becomes ready to send.
    driver = ScriptedDriver([TREE_WITH_ORDER, TREE_WITH_ORDER,
                             TREE_READY_TO_SEND, TREE_READY_TO_SEND])

    with tempfile.TemporaryDirectory() as state_dir:
        bridge = Bridge(driver=driver, state_dir=state_dir, max_rounds=3)

        print("1. waiting for the assistant to finish ...")
        finished = bridge.wait_idle(timeout=5)
        print(f"   finished: {finished}")
        print()

        print("2. reading new tasks ...")
        orders = bridge.read_orders()
        for o in orders:
            print(f"   {o.order_id}  {o.title[:50]}")
        print()

        print("3. reading again (should be de-duplicated) ...")
        again = bridge.read_orders()
        print(f"   new tasks this time: {len(again)}   (expected 0)")
        print()

        print("4. replying ...")
        r = bridge.send("Acknowledged. Starting work.", verify=False)
        print(f"   ok={r.ok}  detail={r.detail}  rounds={bridge.rounds}")
        print()

        print("5. driver actions:")
        for c in driver.calls:
            print(f"   {c[0]:<10} {c[1]}")

    print()
    print("=" * 66)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
