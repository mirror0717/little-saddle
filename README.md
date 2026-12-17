# little-saddle

> Put a saddle on a web chat assistant that has no API.

**English** | [中文](README.zh-CN.md)

---

## What is this

Some chat assistants live in a web page. They have no API, no file system
access, no way to reach your code. You can only type into their input box
and read what appears on screen.

**little-saddle** gives you a clean way to do exactly that:

```
    web chat assistant  (no API, no filesystem)
              ↕  accessibility tree
          little-saddle
              ↕
       your agent  (can run tools)
```

It reads the assistant's output, detects when it has finished writing,
sends messages back, and de-duplicates everything so you never process
the same message twice.

Zero external dependencies. Standard library only.

## Why not OCR

Accessibility trees are structured text. OCR is pixels.

```
                accessibility tree        screen OCR
    accuracy    exact                     depends on render
    code blocks preserved                 often mangled
    element IDs  yes, actionable          no
    i18n        follows app locale        needs per-language models
```

If the target application exposes an accessibility tree, use it.
little-saddle is built around that assumption.

## Install

```bash
pip install little-saddle
```

Requires Python 3.9+.

## Quick start

You provide a **driver** — a small object that talks to the target UI.
See [docs/DRIVER.md](docs/DRIVER.md) for how to write one.

```python
from little_saddle import Bridge

bridge = Bridge(driver=my_driver, state_dir=".saddle")

# 1. wait until the assistant finishes writing
if bridge.wait_idle(timeout=120):
    # 2. read the conversation
    for msg in bridge.read_messages():
        print(f"{msg.sender}: {msg.text[:60]}")

    # 3. look for a task
    for order in bridge.read_orders():
        print(f"order {order.order_id}: {order.title}")

    # 4. reply
    result = bridge.send("Got it, starting now.")
    print(result.ok, result.detail)
```

## Core concepts

### `PanelParser`

Turns raw accessibility-tree text into a structured `PanelSnapshot`.
Pure text processing — testable offline, no UI required.

```python
snap = PanelParser.parse(tree_text)
snap.complete        # has the assistant finished?
snap.input_value     # what's in the input box
snap.send_btn_id     # element id of the send button (empty if not rendered)
snap.action_buttons  # which message action buttons exist
```

### `OrderDetector`

Decides whether a message is "a task for me" versus chit-chat, and
extracts an order id.

```python
order = OrderDetector.detect(message)
if order:
    print(order.order_id, order.title, order.parsed)
```

It is deliberately conservative: **it would rather miss a task than
start work on a greeting.** `parsed=False` means "looks like a task but
had no explicit id" — treat those as needing confirmation.

### `Bridge`

Stateful wrapper over the read/wait/write/send cycle.

```python
bridge.snapshot()          # one read
bridge.read_messages()     # parsed conversation
bridge.read_orders()       # new tasks only (de-duplicated)
bridge.wait_idle()         # block until assistant finished
bridge.send(text)          # send a message
```

## Two rules that took us a while to learn

### 1. Detect completion by the action-button row, not by a "stop" button

When a chat assistant finishes a turn, a row of action buttons appears
under its message (copy / read aloud / share / more actions).
**That row is the completion signal.**

Do **not** look for "the stop-generating button disappeared".
In a desktop app there may be several conversations on screen,
and the stop button may belong to a different one than the panel
you are watching. We built it that way first and it never worked.

```python
snap.complete    # True when >= 3 distinct action buttons are present
```

See [docs/PITFALLS.md](docs/PITFALLS.md) for the full story.

### 2. The send button is lazily rendered

When the input box is empty, chat UIs typically do **not** render a send
button at all. It appears only after there is text.

So the order is:

```
write value  →  re-read tree  →  find send button  →  click
```

Never find the button first.

`Bridge.send()` does this for you.

## Architecture

```
little_saddle/
    parser.py      tree text -> PanelSnapshot, conversation splitting
    detector.py    message -> Order (is this a task?)
    bridge.py      stateful read/wait/write/send, de-duplication
```

The package does not import any UI framework. All platform specifics
live in the driver you pass in.

## Known limitations

| # | Limitation |
|---|---|
| 1 | Windows + UI Automation is the only path we have tested end to end |
| 2 | Element ids change on every re-render — never cache them, always re-read |
| 3 | Completion detection assumes the action-button row exists in the tree; a client that renders it differently needs a custom rule |
| 4 | `send()` verifies by checking the input box is cleared afterwards; a client with slow re-render may need `verify=False` |
| 5 | Reading is snapshot-based: very long conversations may exceed the tree depth/element cap and appear truncated |
| 6 | No streaming token-level reading — you get text after completion, not during |
| 7 | De-duplication is content-hash based; two genuinely identical messages will be collapsed |

**Not verified:** macOS / Linux accessibility backends, Electron apps
other than the one tested, non-Chinese UI locales (the marker strings are
configurable, but untested).

## Testing

```bash
python -B -m unittest discover -s tests -v
```

43 tests, no network, no UI required — everything runs against
recorded accessibility-tree samples in `tests/samples.py`.

## Documentation

- [docs/DRIVER.md](docs/DRIVER.md) — how to write a driver
- [docs/PITFALLS.md](docs/PITFALLS.md) — the traps we hit, and why
- [examples/](examples/) — runnable examples with a dry-run driver

## License

MIT — see [LICENSE](LICENSE).

## Contributing

Issues and pull requests are welcome. If you add a driver for a new
platform, please include recorded tree samples (with personal data
stripped) so the tests can cover it.

**When submitting samples: strip URLs, tab ids, session ids and all
conversation content. Keep only structure.**
