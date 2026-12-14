# AGENTS.md

Guidance for coding agents working in this repository.

## Project Overview

**Zen Layout Tweaks** is a cross-platform (macOS & Windows) custom layout mod for **Zen Browser** (`1.25b+`, tested on `1.25.1b`) designed for Zen's **Multiple Toolbars** layout (`zen.view.use-single-toolbar = false`).

- **Mod ID:** `a54d5a88-64a6-44c3-b97d-71b713295c11` (defined in `theme.json` — **do not change**, as deployed profiles key `zen-themes.json` and `chrome/zen-themes/<id>/` on it).
- **Single cross-platform stylesheet:** `chrome.css` serves both macOS and Windows using `@media (-moz-platform: macos)` and `@media (-moz-platform: windows)`. There is no build step or separate Windows CSS variant.
- **New Tab polish:** `userContent.css` targets `about:newtab` and `about:home` (loaded via `toolkit.legacyUserProfileCustomizations.stylesheets = true`).

## Repository Layout

| Path | Role |
| --- | --- |
| `chrome.css` | Primary browser chrome stylesheet (~5,440 lines, Gecko CSS Nesting). |
| `userContent.css` | `about:newtab` / `about:home` frosted-glass polish. |
| `theme.json` | Zen Mod metadata (`id`, `name`, `description`, `author`, `version`, `enabled`). |
| `zen-layout` | CLI (`status`, `apply`, `rollback`, `check`, `export`). `export` works on all OSes; `status`/`apply`/`rollback`/`check` target macOS Zen profiles. |
| `verify.py` / `verify.js` | Automated Marionette layout, motion, rename, Library, and pixel-paint test suite launched in a disposable Zen profile. |
| `reload.swift` | macOS Accessibility helper invoked by `./zen-layout apply` / `rollback` to trigger `zen.mods.updated-value-observer` in `about:config`. |
| `installers/` | Source files for the universal macOS + Windows export bundle (`install-macos.js`, `Install-macOS.command`, `Uninstall-macOS.command`, `install-windows.ps1`, `Install-Windows.bat`, `Uninstall-Windows.bat`, `README.txt`). |
| `tests/validate.py` | Cross-platform static validation & installer end-to-end test suite (used by CI and local checks). |
| `dist/` | Gitignored output directory for `./zen-layout export` (`zen-layout-tweaks/` and `zen-layout-tweaks.zip`). |

## Map of `chrome.css`

Use this map to jump directly to the relevant section rather than scanning all 5,400+ lines:

| Approximate lines | Section |
| --- | --- |
| `1–29` | Root motion tokens (`--zen-ease-out`, `--zen-ease-standard`, `--zen-ease-exit`, `--zen-spring-glide`, `--zen-spring-pop`) and popover timing. |
| `30–260` | Viewport framing (`.browserSidebarContainer`, square corners, sidebar hairline seam, Split View 50/50 seam & grabber). |
| `261–467` | Compact Mode floating sidebar animation (`--zen-layout-rail-inset` / `--zen-layout-rail-clip`) and opaque `-moz-element(#zen-browser-background)` backing. |
| `468–772` | 2-row `#browser` grid (`36px` full-width `#zen-appcontent-navbar-wrapper` on row 1; `#navigator-toolbox`, `zen-library`, and `#zen-tabbox-wrapper` on row 2), Zen Library slide-over drawer & footer buttons, collapsed `#zen-sidebar-top-buttons`. |
| `773–915` | Top toolbar (`#nav-bar`), window-centered inline `#urlbar-container` (`min-width: 960px` breakpoint + Windows clearance), standardized `32px` `.toolbarbutton-1` geometry. |
| `916–1145` | Right-side sidebar grid placement, platform-guarded window controls (`@media (-moz-platform: macos)` fixed traffic lights vs `@media (-moz-platform: windows)` native flow + right-side docked rescue). |
| `1161–1593` | Native collapsed (`zen-sidebar-expanded != true`) `60px` docked icon rail → `~230px` hover overlay expansion. |
| `1594–1951` | Inline & Floating URL bar, anchored `.urlbarView` dropdown, `#zen-loading-progress-bar`. |
| `1952–3370` | Sidebar tabs (`40px` rows, `22px` icon axis, `48px` label axis), inline renaming (`#tab-label-input`), Split View concentric tab capsules, Zen Folders, Essentials (`3–4` col expanded grid & `48px` collapsed 2-col capsule), pinned separator auto-hiding, ghost/unloaded dimming, tab sublabels. |
| `3371–3957` | Sidebar footer utility buttons (`6px` squared), Workspace Switcher (expanded sliding-pill & collapsed pill/dot switcher), sidebar notifications. |
| `3958–4649` | Mod-managed `60px` docked hover rail (`@media -moz-pref("zen.layout.tweaks.hover-rail")`) running under `zen.view.sidebar-expanded = true`. |
| `4650–end` | Sidebar media player, Zen Glance (`12px` sheet + circular pills), OKLCH navbar gradient harmony, `#statuspanel` with CSS Anchor Positioning Findbar avoidance, floating `14px` Findbar, `#PersonalToolbar` bookmarks bar, toasts, arrow panels/menus, downloads, confirmation hints, tab previews, `@media (forced-colors: active)`. |

## Non-Negotiable Architectural Invariants

Breaking any of these will fail `verify.py` or break cross-platform support:

1. **Scope platform window controls strictly.**
   - Zen's `ZenVerticalTabsManager.mjs` puts macOS traffic lights inside `#zen-sidebar-top-buttons` (docked left sidebar), which this mod collapses to `0px` (`overflow: hidden`) so row 2 starts cleanly under the toolbar. That is why the `@media (-moz-platform: macos)` block pins `.titlebar-buttonbox-container` with `position: fixed; top: 8px; inset-inline-start: 11px; width: 70px; height: 20px;` and adds `padding-inline-start: 81px` + `pointer-events: none` pass-through on `#nav-bar`.
   - On Windows (left sidebar & Compact Mode), Zen places `.titlebar-buttonbox-container` natively at the right end of `#nav-bar`. Keep it in normal flow under `@media (-moz-platform: windows)` (preserving Windows 11 Snap Layouts) with `padding-inline-end: 0 !important;` and `calc(100% - 540px)` URL bar clearance.
   - Only when Zen places Windows caption buttons inside `#zen-sidebar-top-buttons` (right-side docked mode) does the `:has(#navigator-toolbox > #zen-sidebar-top-buttons > .titlebar-buttonbox-container)` rescue activate.
   - **Never** add unguarded `.titlebar-buttonbox-container` or `#nav-bar` left-padding overrides outside `@media (-moz-platform: ...)`.

2. **Respect layout exclusions.**
   - Main grid & toolbar rules exclude `[inDOMFullscreen="true"]`, `[customizing]`, `[zen-single-toolbar="true"]`, and `[popup-window]`. Keep those guards on new top-level layout rules.

3. **Zero layout shift invariants (enforced by `verify.py` to `<= 1px`).**
   - Toolbar is `36px` tall; inline `#urlbar-container` is `32px` tall at `top: 2px` and horizontally centered on `window.innerWidth / 2` when `window.innerWidth >= 960`.
   - macOS traffic lights remain at `[17, 11, 60, 14]` windowed, pass hit-testing at `x = 23, 47, 70`, and hide in fullscreen & DOM fullscreen; first nav button sits at `x = 81px` windowed / `11px` fullscreen.
   - Docked sidebar, floating sidebar, and `zen-library` start flush below `#zen-appcontent-navbar-wrapper` (toolbar + bookmarks bar when visible).
   - Hovering Compact Mode sidebar, hovering the `60px` icon rail, switching workspaces (with/without Essentials), and opening/closing `zen-library` must **not** shift page or toolbar bounds.
   - Hover-expanded `60px` icon rail geometry must match permanent expanded sidebar geometry (`22px` icon axis, `48px` label axis, `48px` collapsed Essentials capsule).
   - Hovering or leaving the top-left macOS traffic lights must **not** trigger hover-rail expansion (do not use `[zen-has-hover]` to expand the hover rail; rely on `:hover:not(:has(> #zen-sidebar-top-buttons:hover, .titlebar-buttonbox-container:hover))`).

4. **Opaque live backing for overlays.**
   - Compact floating sidebar, hover-expanded rail, and `zen-library` must remain opaque (`alpha >= 254`) using `background-image: -moz-element(#zen-browser-background)` over a solid fallback `background-color` so bright/contrasting page backgrounds never bleed through.

5. **Inline renaming & tab sublabels.**
   - Keep `zen.view.sidebar-expanded = true` compatible with `zen.layout.tweaks.hover-rail` so inline renaming of tabs, folders, and workspaces stays functional in both expanded and rail modes (24px `#tab-label-input`, zero horizontal text jump, original label & close button hidden during edit).
   - Keep `.zen-tab-sublabel` hidden on normal/pending tabs and unloaded pinned-changed tabs at rest, while visible when `[zen-show-sublabel]` is present.

6. **`userContent.css` Stylo limitation.**
   - Gecko/Stylo ignores `::part()` selectors in `USER_SHEET` (`userContent.css`). Style shadow-DOM hosts (`moz-button.open-customization-button`, `content-search-handoff-ui`) via inherited CSS custom properties on the host element.

7. **Accessibility & motion.**
   - Guard animations/transitions with `@media (prefers-reduced-motion: reduce)` / `no-preference`.
   - Preserve `@media (forced-colors: active)` overrides at the end of `chrome.css`.

8. **Installer constraints.**
   - `installers/install-macos.js` must remain pure macOS JXA (`/usr/bin/osascript -l JavaScript`) with zero external dependencies (must work on stock macOS without Xcode Command Line Tools, Homebrew, Python, or Node).
   - `installers/install-windows.ps1` must remain pure ASCII, compatible with both Windows PowerShell 5.1 and PowerShell 7+ (`Set-StrictMode -Version Latest`, UTF-8 without BOM via `[System.Text.UTF8Encoding]::new($false)`, no `-AsHashtable`, avoid `$Profile` param name collision).
   - Both installers must merge `zen-themes.json` (preserving other mods), rebuild `chrome/zen-themes.css` directly so styles apply on first launch, back up modified files before writing, and cleanly remove only managed blocks on uninstall.

## Common Commands

```sh
# Cross-platform static checks + installer end-to-end test (fast, no Zen launch)
python3 tests/validate.py

# Fast macOS layout verification in a disposable Zen profile (use while iterating)
./zen-layout check --quick

# Full macOS verification (fullscreen, bookmarks hidden/visible, paint over contrasting pages)
./zen-layout check

# Before/after toolbar paint regression check against HEAD
git show HEAD:chrome.css > /tmp/zen-layout-before.css
./zen-layout check --baseline /tmp/zen-layout-before.css --report /tmp/zen-layout-results.json

# Deploy to local macOS Zen profile (keep Zen open; requires Accessibility permission)
./zen-layout status
./zen-layout apply
./zen-layout rollback

# Build universal macOS + Windows export bundle (dist/zen-layout-tweaks.zip)
./zen-layout export
```

## Verification Checklist Before Finishing a Change

Follow [`.agents/skills/zen-layout-verify/SKILL.md`](.agents/skills/zen-layout-verify/SKILL.md) for the tiered verification & deploy workflow. Key gates:

1. Run `python3 tests/validate.py` (always — verifies CSS braces, JSON, Python/JS/shell syntax, export packaging, and OS-native installer round-trip).
2. If you modified `chrome.css`, `userContent.css`, `verify.py`, or `verify.js` on macOS with Zen Browser installed:
   - Run `./zen-layout check --quick` for any CSS/layout edit.
   - Run full `./zen-layout check` if you touched toolbar paint, sidebar backing, fullscreen, Compact Mode, right-side rail, or bookmarks bar geometry.
3. Verify affected states: light & dark schemes, left & right sidebar, docked & Compact Mode, `zen.layout.tweaks.hover-rail`, Zen Library, Split View, Glance, macOS & Windows `@media (-moz-platform: ...)` branches, and `prefers-reduced-motion`.
4. Do not commit generated `dist/` outputs, local profile backups, or machine-specific paths.
