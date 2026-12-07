# Contributing to Zen Layout Tweaks

Thanks for contributing! Before making edits, read [AGENTS.md](./AGENTS.md) for the `chrome.css` section map and the architectural invariants enforced by the automated test suite.

## Guidelines

1. **Keep `chrome.css` cross-platform.**
   - Gate any OS-specific window control or titlebar overrides inside `@media (-moz-platform: macos)` or `@media (-moz-platform: windows)`.
   - Never break left-sidebar native Windows caption buttons (keep them in `#nav-bar` normal flow so Windows 11 Snap Layouts keep working).
2. **Preserve layout exclusions and accessibility.**
   - Main layout overrides must skip `[zen-single-toolbar="true"]`, `[customizing]`, `[popup-window]`, and `[inDOMFullscreen="true"]`.
   - Guard animations/transitions for `prefers-reduced-motion: reduce` and preserve `@media (forced-colors: active)` support.
3. **Keep installers zero-dependency.**
   - `installers/install-macos.js` must run on stock macOS via `/usr/bin/osascript -l JavaScript`.
   - `installers/install-windows.ps1` must remain pure ASCII and compatible with Windows PowerShell 5.1 and PowerShell 7+ (UTF-8 without BOM).

## Local Testing

Run the cross-platform validator (fast, no browser launch):

```sh
python3 tests/validate.py
```

On macOS with Zen Browser installed, run the automated Marionette checks:

```sh
./zen-layout check --quick
```

For toolbar paint, fullscreen, Compact Mode, bookmarks bar, or right-side rail edits, run the full check:

```sh
./zen-layout check
```

## Pull Requests

- Describe what changed visually or behaviorally and which OSes/layouts you verified (macOS, Windows, left/right sidebar, Compact Mode, hover rail, light/dark).
- Include before/after screenshots for visible UI changes.
- Do not commit `dist/` build artifacts or local profile backups.
