# Security review

How releases of this project are checked before publication.

> **This document describes the method. It intentionally contains no
> denylist, no internal names, and no scanner source.**
>
> The scanner itself is a local tool and is never published — see
> [Why the scanner is not in this repository](#why-the-scanner-is-not-in-this-repository).

---

## The problem with "0 findings"

A scan reporting zero findings can mean two very different things:

```
a   the tree is clean
b   the rules are broken and match nothing
```

A bare "0 findings" cannot tell those apart. Any scan result has to be
backed by evidence that the scanner actually works.

---

## Three ways a scanner can lie

These are not hypothetical — all three happened while building this
project, each caught by an independent reviewer.

### 1. The scanner excludes itself

If the scanner skips its own file, and its own file is the only one
containing sensitive strings, the result is meaningless: it reports
"0 findings across N files" while never reading the one file that
matters.

**Guard:** decide explicitly which side of the boundary the scanner is on,
and assert it in code.

- If the scanner **is** part of the published tree, it must scan itself
  and fail if it is excluded. Report `self_scanned=yes`.
- If the scanner is **not** published (the case for this project — see
  [below](#why-the-scanner-is-not-in-this-repository)), it must assert it
  is *outside* the scan set and fail if it ever appears inside.
  Report `scanner_outside_tree=yes`.

Either way the invariant is checked, not assumed. What must never happen
is a silent exclusion with no assertion.

### 2. The denylist covers only part of the vocabulary

A denylist written for one script or one naming convention silently
misses anything outside it. In our case a list of ASCII transliterations
missed names written in Chinese; one such name survived into a generated
manifest.

**Guard:** every identifier added to the project must be added to the
denylist in the same commit, and the denylist test must cover the new
form.

### 3. The denylist matches nothing

A typo in a pattern, or a bad escape, produces a scanner that always
passes.

**Guard:** feed known-bad samples to the real rules and assert each one
is caught. Also feed known-clean samples and assert none are flagged.

---

## Why the scanner is not in this repository

Even with the denylist stored as encoded values, it remains trivially
reversible. Illustrative example:

```python
>>> "".join(chr(c) for c in (0x41, 0x42, 0x43))
'ABC'
```

Encoding stops a human reading over your shoulder. It does nothing
against anyone who runs the code.

So a published scanner that contains a denylist **is** a published
denylist. That turns the verification tool into the leak.

**Therefore:**

| Location | Contents |
|---|---|
| Published repo | This document. Method only. |
| Local dev tree | The scanner, the denylist, the rule tests, the manifest generator |

The local tooling lives in a directory excluded by `.gitignore`. Release
builds verify that nothing from it reaches the published tree.

---

## Verification checklist

The scanning tools live **outside this repository** (see above). Set a
variable pointing at them, then run all five; every one must exit 0.

```bash
# point this at wherever you keep the local tools
SADDLE_TOOLS="${SADDLE_TOOLS:-../_saddle-tools}"

cd .                                                        # inside the project
python -B -m unittest discover -s tests                     # package behaviour
python -B "$SADDLE_TOOLS/test_denylist.py"                  # rules actually match
python -B "$SADDLE_TOOLS/security_review.py"                # tree clean, scanner outside
python -B "$SADDLE_TOOLS/release_manifest.py"               # file list + hashes
python -B "$SADDLE_TOOLS/verify_manifest.py"                # manifest has no local artifacts
```

On Windows with PowerShell:

```powershell
$SADDLE_TOOLS = "..\_saddle-tools"
python -B "$SADDLE_TOOLS\test_denylist.py"
python -B "$SADDLE_TOOLS\security_review.py"
python -B "$SADDLE_TOOLS\release_manifest.py"
python -B "$SADDLE_TOOLS\verify_manifest.py"
```

If the tools cannot find the project, set `SADDLE_PROJECT` to the project
root explicitly. They locate it in this order: `SADDLE_PROJECT` →
walking up from the current directory → sibling folder named
`little-saddle`.

---

## Injection test — the strongest check

Rule unit tests are good. **Injecting a leak into a real copy is better**,
because it exercises the whole path: file discovery, decoding, matching,
reporting.

```bash
# 1. copy the tree somewhere disposable
cp -r . /tmp/inject-test

# 2. plant a leak — use a realistic form, embedded in a sentence,
#    not a bare word on its own line
echo 'prepared for internal review (INTERNAL_NAME)' >> /tmp/inject-test/README.md

# 3. run the scanner there (the scanner lives outside the project)
cd /tmp/inject-test && python -B "$SADDLE_TOOLS/security_review.py"
# expect: findings >= 1, exit 1, report naming README.md and the line

# 4. clean up
rm -rf /tmp/inject-test
```

If the scanner reports PASS after a leak was planted, the scanner is
broken. Fix it before trusting any clean result.

> Embed the identifier inside normal prose. A bare word on its own line is
> easier to match and proves less than a name buried in a sentence.

---

## What the scanner does not catch

Be honest about coverage. Automated scanning cannot detect:

- **Semantic leaks** — prose that describes internal structure without
  using any denylisted token
- **Images and screenshots** — pixel content is not scanned
- **Git history** — if a tree was ever committed before cleaning, the
  history still holds it
- **Runtime-acquired secrets** — values fetched at run time, never
  present on disk

Those require human review.

**The scanner is a floor, not a ceiling.**

---

## Adding a new internal identifier

1. Add it to the denylist in the **local** scanner.
2. Add a positive case to `test_denylist.py`, in the same encoded form.
3. Run the full checklist.
4. Run the injection test once with the new word.

Because the scanner never ships, encoding is a convenience against
accidental glancing, not a security boundary. The security boundary is
**the scanner not being published at all**.

---

## Reporting a concern

If you find a string in this repository that looks like it should not be
public, please open an issue without quoting it. We will confirm, remove
it, and — if it ever appeared in a released tag — say so explicitly in
the release notes.
