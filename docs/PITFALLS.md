# PITFALLS

Traps we actually hit while building this, and why the code looks the
way it does. Every item here has a corresponding test.

---

## 1. `splitlines()` silently corrupts structured logs

**Symptom**

Parsing a JSONL event log gave 4 "bad lines" and 2 sequence gaps.
The file looked corrupted.

**Cause**

`str.splitlines()` splits on more than `\n`. It also splits on:

```
\v  \f  \x1c  \x1d  \x1e  \x85  \u2028  \u2029
```

Those characters occur naturally inside tool output — compressed
JavaScript bundles contain `\x0b`, `\x1c`, `\x1d`, `\x1e` as string
literals. So a single JSON object got sliced into several "lines",
none of which parsed.

**Fix**

```python
lines = text.split("\n")      # not splitlines()
```

Result after the fix: 0 bad lines, 0 gaps. The data was never corrupted.

**Lesson**

> For machine-generated line-oriented data, split on `\n` only.
> `splitlines()` is for human text.

---

## 2. Multi-frame compression: reading one frame loses everything

**Symptom**

A 47 MB compressed log decompressed to 291 bytes — one line.

**Cause**

The writer appends one compressed frame per event. A naive decompressor
stops at the first frame boundary.

**Fix**

```python
import zstandard as zstd
with open(path, "rb") as fh:
    reader = zstd.ZstdDecompressor().stream_reader(fh, read_across_frames=True)
    data = reader.read()
```

`read_across_frames=True` is the whole ballgame. Without it you get the
first event and nothing else.

**Numbers from the real case**

```
single frame       291 bytes        1 line
across frames      221,715,274 bytes   83,831 lines
```

**Lesson**

> When a file format is append-only and compressed per record,
> always read across frames.

---

## 3. Pressing Enter does not send

**Symptom**

```python
window.press_key("Enter")     # reports dispatched = True
```

…and the text is still sitting in the input box.

**Cause**

The application's own keyboard handling is not driven by the
window-level key message path we used. Also, in a desktop setup with
several windows, focus may be in another window.

**Fix**

Click the send button. Not the keyboard.

```python
driver.invoke(send_btn_element_id)
```

**Lesson**

> Do not assume keyboard shortcuts work through synthetic input.
> If a button exists, use it.

---

## 4. The send button is lazily rendered

**Symptom**

Looking for the send button while the input box is empty returns nothing.
The element simply is not in the tree.

**Cause**

Chat UIs render the send button conditionally on there being text.
Empty input → no button in the DOM/accessibility tree at all.

**Fix**

Order matters:

```
1  write value
2  re-read the tree (the button now exists)
3  find send button
4  invoke
```

`Bridge.send()` polls up to ~3 s for the button to appear after writing.

**Lesson**

> Do not look for a control before the state that makes it exist.

---

## 5. Element ids change on every re-render

**Symptom**

An element id captured a minute ago no longer resolves.

**Cause**

Accessibility runtime ids are regenerated when the UI re-renders.
Chat UIs re-render constantly (every token while streaming).

**Fix**

Never cache element ids across operations. **Always re-read the tree
immediately before the action**, in the same synchronous step.

little-saddle does this inside `send()`:

```python
snap = self.snapshot()          # fresh read
self.driver.set_value(snap.input_id, text)
...
snap2 = self.snapshot()         # fresh read again — button id is new
self.driver.invoke(snap2.send_btn_id)
```

**Lesson**

> Treat element ids as valid only for the snapshot they came from.

---

## 6. Whole-page documents pollute text extraction

**Symptom**

Extracting "text" from the tree produced tens of thousands of characters,
including content from other tabs.

**Cause**

The root `Document` node has a cached value equal to the entire page
text. Matching by keyword picked it up.

**Fix**

1. Derive a **thread prefix** from the input box element id and ignore
   everything outside it.
2. Match lines by **line-start anchor** for the element kind:

```python
m = re.match(r"^\s*-\s*\[([0-9/]+)\]\s+Text\b", line)
```

**Lesson**

> Scope extraction to the smallest container that contains only your panel.
> Anchor regexes to line start, not to substrings.

---

## 7. Attribute order is not stable — don't anchor on the tail

**Symptom**

Regex worked on some lines, failed on others with identical-looking text.

**Cause**

These two forms both occur:

```
Text "name" = "value" patterns=[...]
Text selectionWritable=true "name" = "value" selection=unavailable patterns=[...]
```

A pattern like `\]\s*=\s*"(.*)"` fails on the second — there are
attributes between `]` and `=`.

And `[^=]*` fails differently: it stops at the first `=` inside
`selectionWritable=true`.

**Fix**

Use `.*?` between the anchor and the first quote, and do not require
`patterns=` at the end:

```python
TEXT_RE_VALUE = re.compile(
    r"\]\s+Text\b.*?\"(.*?)\"\s*=\s*\"(.*?)\"\s*(?:selection=|patterns=|$)")
```

**Lesson**

> Do not write "exclude this character" patterns against attribute
> lists. The order is not contractual.

---

## 8. Completion detection: use the action-button row

**Symptom**

We first detected "assistant finished" by looking for the absence of a
"stop generating" button. It never worked reliably.

**Cause**

In a desktop app, multiple conversations can be mounted at once.
The stop button we were watching belonged to **a different panel**
(it was our own agent's session in another part of the UI).
Reading it made the target panel look permanently busy.

**Fix**

The reliable signal is the **row of message action buttons** that appears
under a finished message:

```
copy / like / read aloud / share / more actions
```

Three or more distinct kinds → turn is complete.

```python
snap.complete    # >= COMPLETE_MIN_ACTIONS distinct action buttons
```

**Why it is better**

The action row belongs to the message itself. It cannot be confused with
another conversation's controls.

**Lesson**

> Prefer a positive signal owned by the thing you are watching
> over a negative signal that might be owned by something else.

---

## 9. BOM breaks anchored regexes

**Symptom**

A reply that reads `通过。...` failed to match `^\s*通过`.

**Cause**

The text began with U+FEFF (byte order mark). It is not whitespace, so
`\s*` does not consume it.

**Fix**

Strip zero-width characters before parsing:

```python
for ch in ("\ufeff", "\u200b", "\u200c", "\u200d", "\u2060"):
    text = text.replace(ch, "")
text = text.strip()
```

**Lesson**

> Any text crossing a system boundary may carry invisible characters.
> Strip them before anchoring.

---

## 10. Hand-written timestamps are always wrong

**Symptom**

Three different agents, in one day, put a wrong timestamp in a report:

```
wrote 20:15   actual 19:55
wrote 19:20   actual 19:05
wrote 20:10   actual 19:53
```

**Cause**

Typing a time from memory or assumption. This is not carelessness —
it is an unreliable action performed under time pressure.

**Fix**

Never write a time literal. Generate it:

```python
time.strftime("%Y-%m-%d %H:%M:%S")
```

**Lesson**

> If a value can be generated, do not type it.

---

## 11. Generating a manifest before the last edit

**Symptom**

A delivery manifest (file → sha256) listed a file whose hash no longer
matched, because the file was edited after the manifest was generated.

```
16:44:50  manifest generated
16:45:26  file edited
16:45:36  delivery submitted   ← hash already stale
```

**Fix**

Strict order, no exceptions:

```
finish all edits
  → run tests
  → confirm no stale numbers
  → generate manifest        ← last write
  → verify immediately
  → touch nothing else
```

**Lesson**

> Evidence must be generated after the object under test is frozen.
> Otherwise the evidence proves nothing.

---

## 12. Test scripts that don't ship are not evidence

**Symptom**

A report claimed "13/13 and 11/11 tests passed". The reviewer could not
find any `test_*.py` in the delivery — they were in a temp directory.

**Why it matters**

The reviewer can only re-run what you shipped. Claimed numbers without
shipped scripts are unfalsifiable.

**Fix**

```
every number in a report
  → the script must be in the delivery directory
  → the report must give the exact command
  → the report must include real output (exit code + RESULT line)
```

**Lesson**

> A number without a reproducible script is a claim, not evidence.
