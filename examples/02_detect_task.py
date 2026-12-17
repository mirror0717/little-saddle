# -*- coding: utf-8 -*-
"""Example 2 — detect a task from the conversation, offline.

Run:

    python -B examples/02_detect_task.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from samples import TREE_CHITCHAT, TREE_NO_ACTION, TREE_WITH_ORDER   # noqa: E402
from little_saddle import Bridge, make_dry_run_driver                # noqa: E402

CASES = [
    ("real task", TREE_WITH_ORDER),
    ("chit-chat", TREE_CHITCHAT),
    ("explicitly no action", TREE_NO_ACTION),
]


def main() -> int:
    print("=" * 66)
    print("Task detection")
    print("=" * 66)
    print()

    for label, tree in CASES:
        bridge = Bridge(driver=make_dry_run_driver(tree))
        orders = bridge.read_orders()

        print(f"[{label}]")
        if not orders:
            print("  -> not a task, ignored")
        else:
            for o in orders:
                flag = "explicit id" if o.parsed else "inferred (confirm first)"
                print(f"  -> order_id : {o.order_id}")
                print(f"     title    : {o.title[:60]}")
                print(f"     source   : {flag}")
        print()

    print("=" * 66)
    print("Note: detection is deliberately conservative.")
    print("It would rather miss a task than act on a greeting.")
    print("=" * 66)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
