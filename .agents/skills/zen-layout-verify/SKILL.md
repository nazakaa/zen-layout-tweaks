---
name: zen-layout-verify
description: Verify, test, apply, or visually diff Zen Layout Mod changes. Use when editing chrome.css, userContent.css, verify.py/verify.js, or installers, diagnosing Zen sidebar/toolbar/fullscreen/tab UI bugs, or deploying/exporting the mod.
---

# Zen Layout Mod Verification Loop

Keep every edit anchored to the invariants in `AGENTS.md` (single source of truth for `chrome.css` line map, geometry bounds, and installer constraints) and verified by the automated suite before finishing.

## 1. Choose the verification tier

Run the lowest tier that covers everything you touched — always starting with static validation:

| Change scope | Required commands |
| --- | --- |
| Any file (`chrome.css`, `userContent.css`, `theme.json`, `installers/`, `tests/`) | `python3 tests/validate.py` |
| Targeted CSS/layout tweak (icons, hover effects, tabs, findbar, spacing) | `python3 tests/validate.py` + `./zen-layout check --quick` |
| Shared layout/paint (toolbar, bookmarks bar, fullscreen, Compact Mode, hover-rail, right-side sidebar, opaque backing, `verify.py`/`verify.js`) | `python3 tests/validate.py` + `./zen-layout check` |
| Toolbar paint or visual regression risk | `git show HEAD:chrome.css > /tmp/zen-layout-before.css` then `./zen-layout check --baseline /tmp/zen-layout-before.css --report /tmp/zen-layout-results.json` |
| Export bundle (`installers/`, `theme.json`, release packaging) | `python3 tests/validate.py` + `./zen-layout export` |

## 2. Diagnose bugs before editing

1. Locate the owning block via the `Map of chrome.css` table in `AGENTS.md` rather than scanning the full file.
2. Check whether `verify.py` / `verify.js` already tests the broken state; if not, add a deterministic assertion for the regression so the loop goes red before fixing and green after.
3. Confirm platform scoping (`@media (-moz-platform: macos)` vs `windows`) and layout exclusions (`[inDOMFullscreen="true"]`, `[customizing]`, `[zen-single-toolbar="true"]`, `[popup-window]`) before adding selectors.

## 3. Deploy to local profile (when asked)

1. Run `./zen-layout status` to confirm no unexpected edits in the installed Zen profile.
2. Run `./zen-layout apply` (reloads Zen automatically via `reload.swift`; use `./zen-layout rollback` immediately if a live regression appears).

## Completion criteria

- `python3 tests/validate.py` passes with 0 errors.
- Appropriate `./zen-layout check` tier passes on macOS for any CSS or verifier edit (0 layout shift > 1px, opaque overlay backing intact).
- Affected states checked: light/dark, left/right sidebar, docked/Compact/hover-rail, macOS/Windows guards, and `prefers-reduced-motion`.
- No generated `dist/` artifacts or local profile backups staged in git.
