# -*- coding: utf-8 -*-
"""Example 1 — read a conversation, offline.

Run:

    python -B examples/01_read_conversation.py

Uses a recorded tree sample, no real UI needed.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from samples import TREE_COMPLETE                       # noqa: E402
from little_saddle import Bridge, make_dry_run_driver   # noqa: E402


def main() -> int:
    # A dry-run driver serves a fixed tree and records actions.
    driver = make_dry_run_driver(TREE_COMPLETE)
    bridge = Bridge(driver=driver)

    snap = bridge.snapshot()

    print("=" * 60)
    print("Panel state")
    print("=" * 60)
    print(f"  input box present : {bool(snap.input_id)}")
    print(f"  finished writing  : {snap.complete}")
    print(f"  action buttons    : {sorted(set(snap.action_buttons))}")
    print()

    print("=" * 60)
    print("Conversation")
    print("=" * 60)
    for msg in bridge.read_messages():
        who = {"user": "you", "assistant": "assistant"}.get(msg.sender, "?")
        body = msg.text.replace("\n", " ")
        print(f"  {who:>10}: {body}")

    print()
    print("=" * 60)
    print("Dry-run driver got", len(driver.calls), "action(s)")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
