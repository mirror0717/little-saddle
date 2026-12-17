# Writing a driver

A **driver** is the only platform-specific piece. It is a small object
with three methods. little-saddle never imports a UI framework itself.

```python
class Driver:
    def read_tree(self) -> str:
        """Return the accessibility tree of the target panel as text."""

    def set_value(self, element_id: str, value: str) -> None:
        """Write `value` into the element identified by `element_id`."""

    def invoke(self, element_id: str) -> None:
        """Invoke the default action of `element_id` (usually a click)."""
```

That's it. Three methods.

---

## The tree text format

little-saddle expects a **line-oriented, indented dump**. One element per
line, roughly like this:

```
- [<element_id>] <Kind> <attributes> "name" = "value" patterns=[...]
```

Concretely, lines that matter:

```
- [1/2/3/4/5/300] Edit valueWritable=true "询问 ChatGPT" = "hello" patterns=["Value"]
- [1/2/3/4/5/999] Button "发送" patterns=["Invoke"]
- [1/2/3/4/5/200] Button "复制" patterns=["Invoke"]
- [1/2/3/4/5/104] Text "Some message text" = "Some message text" patterns=["ScrollItem"]
```

Requirements little-saddle relies on:

| Requirement | Why |
|---|---|
| Element id inside `[...]` | Used to address the element later |
| Element kind word (`Edit` / `Button` / `Text`) right after the id | Distinguishes input boxes from buttons from text |
| Name in double quotes | Input box is found by name; action buttons are matched by name |
| Ids share a common prefix per panel | Thread isolation — see below |
| Indentation with `-` and spaces | Not strictly required, but keep it readable |

### Element ids must be hierarchical

Ids like `1/2/3/4/5/300` are interpreted as a path.
little-saddle derives the **thread prefix** from the input box id
(everything except the last segment) and then only considers elements
under that prefix.

```
input box  1/2/3/4/5/300
prefix     1/2/3/4/5/
in scope   everything starting with 1/2/3/4/5/
out of scope  anything else on screen
```

**This isolation is not optional.** Without it, a "stop generating"
button belonging to a different conversation will make your panel look
permanently busy. See [PITFALLS.md](PITFALLS.md) trap #4.

If your platform gives flat, non-hierarchical ids, synthesise a prefix
by grouping elements under their visual container.

---

## Reference: Windows + UI Automation

Windows exposes accessibility trees through UI Automation (UIA).
Python can reach it via [`uiautomation`](https://pypi.org/project/uiautomation/)
or `comtypes`. A minimal dump walker:

```python
import uiautomation as auto

def dump(node, out, depth=0, counter=None):
    """Walk a UIA subtree and emit little-saddle tree text."""
    if counter is None:
        counter = {"n": 0}

    while node:
        nid = counter["n"] = counter["n"] + 1
        kind = node.ControlTypeName.replace("Control", "")   # Edit / Button / Text
        name = (node.Name or "").replace('"', "'")
        value = ""
        try:
            if hasattr(node, "GetValuePattern") and node.IsValuePatternAvailable():
                value = (node.GetValuePattern().Value or "").replace('"', "'")
        except Exception:
            pass

        indent = "  " * depth
        line = f'{indent}- [{nid}] {kind} "{name}"'
        if value:
            line += f' = "{value}"'
        line += ' patterns=[]'
        out.append(line)

        dump(node.GetFirstChildControl(), out, depth + 1, counter)
        node = node.GetNextSiblingControl()
```

**Id stability.** UIA `RuntimeId`s change on re-render. Do not persist
them. Generate your own ids per dump and hand them back only within the
same snapshot cycle — that is what little-saddle does (it re-reads the
tree immediately before every action).

### Minimal working driver

```python
import uiautomation as auto

class UiaDriver:
    def __init__(self, window_title_substring: str):
        self.window = auto.WindowControl(
            searchDepth=1, SubName=window_title_substring)

    def _walk(self):
        out, ids = [], {}
        counter = {"n": 0}

        def rec(node, depth):
            while node:
                counter["n"] += 1
                nid = counter["n"]
                ids[nid] = node
                kind = node.ControlTypeName.replace("Control", "")
                name = (node.Name or "").replace('"', "'")
                value = ""
                try:
                    if node.IsValuePatternAvailable():
                        value = (node.GetValuePattern().Value or "").replace('"', "'")
                except Exception:
                    pass
                line = f'{"  " * depth}- [{nid}] {kind} "{name}"'
                if value:
                    line += f' = "{value}"'
                line += " patterns=[]"
                out.append(line)
                rec(node.GetFirstChildControl(), depth + 1)
                node = node.GetNextSiblingControl()

        rec(self.window, 0)
        return "\n".join(out), ids

    def read_tree(self) -> str:
        self._ids = {}
        text, self._ids = self._walk()
        return text

    def set_value(self, element_id: str, value: str) -> None:
        node = self._ids[int(element_id)]
        node.GetValuePattern().SetValue(value)

    def invoke(self, element_id: str) -> None:
        self._ids[int(element_id)].Invoke()
```

**Caveats for the flat ids above:** they are sequential integers, not
hierarchical, so thread isolation degrades to "everything in this window".
That is usually fine when you scope the walk to a single panel window.
If your panel shares a window with other conversations, you need to walk
from a container element that holds only that panel.

---

## Reference: macOS

macOS exposes `AXUIElement` trees through the Accessibility API.
Reachable from Python via [`pyobjc`](https://pypi.org/project/pyobjc/):

```python
from ApplicationServices import (
    AXUIElementCreateApplication, AXUIElementCopyAttributeValue,
    kAXChildrenAttribute, kAXRoleAttribute, kAXTitleAttribute,
    kAXValueAttribute, kAXDescriptionAttribute,
)
```

Same three-method contract. **Untested** — if you get this working,
please open a PR with recorded tree samples (personal data stripped).

---

## Reference: Linux (AT-SPI)

Linux desktops expose trees through **AT-SPI** (D-Bus).
Python bindings: [`pyatspi`](https://pypi.org/project/pyatspi/) or
`gdbus` calls against `org.a11y.atspi`.

Same contract. **Untested.**

---

## Writing a driver for something else

Anything that can produce text can be a driver. Examples:

- Electron apps with a debugging port: read the DOM through CDP,
  serialise to little-saddle tree text.
- A terminal UI: dump the screen model.
- A test harness: serve recorded samples (see `make_dry_run_driver`
  in `little_saddle.bridge`).

**You do not need a real UI to develop against little-saddle.**
Record one real tree, then iterate offline.

---

## Checklist before you ship a driver

```
[ ] read_tree() returns a stable, complete dump
[ ] element ids are unique within one dump
[ ] ids are hierarchical (or you scope the walk to one panel)
[ ] set_value() actually changes the input box
[ ] invoke() actually clicks the button
[ ] re-reading the tree after set_value shows a send button
[ ] no credentials, tokens, or personal data are read or logged
[ ] a test exists that runs against a recorded sample
```
