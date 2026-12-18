<div align="center">
  <img src="./favicon.png" width="72" height="72" alt="Zen Layout Tweaks" />
  <h1>Zen Layout Tweaks</h1>
  <p>A cross-platform (<strong>macOS &amp; Windows</strong>) layout and UI polish mod for <strong>Zen Browser</strong> (<code>1.25b+</code>, Multiple Toolbars layout).</p>
</div>

It gives Zen a full-width `36px` top toolbar with a true window-centered inline address bar, an opaque workspace-matched floating sidebar & Zen Library, a `60px` hover-expanding docked icon rail with inline renaming, concentric Split View & Essentials geometry, and a frosted-glass New Tab page.

---

## Highlights

- **Full-width `36px` top toolbar & centered address bar**
  - Mirror-equal edge spacing (`11px` inline padding, `17px` glyph axis), `32px` inline address field locked to window center (`max-width: min(720px, 56vw)`), muted-at-rest extension icons, and `#zen-loading-progress-bar` running cleanly along the bottom border.
  - **Cross-platform window controls:** pins native colored macOS traffic lights at `(17px, 11px)` across every windowed state (hidden in fullscreen), while keeping Windows `— □ ×` buttons native and flush top-right (preserving Windows 11 Snap Layouts, plus a right-side docked sidebar rescue).
  - Symmetric `.urlbarView` dropdown, frosted Floating URL Bar command-palette card, and aligned `#PersonalToolbar` bookmarks bar (`x = 17px` first icon).
- **Zero-shift sidebar, Compact Mode & Zen Library**
  - Both sidebars and `zen-library` sit below the toolbar (and bookmarks bar when visible) with identical top tab alignment.
  - Floating Compact Mode sidebar, hover-expanded icon rail, and Zen Library mirror `#zen-browser-background` via opaque `-moz-element(#zen-browser-background)` so page bounds stay fixed and page colors never bleed through.
  - Full support for both left-docked and right-docked (`zen.tabs.vertical.right-side`) layouts.
- **Docked sidebar & `60px` hover rail**
  - Expanded sidebar (`~230px`) and hover-expanded `60px` icon rail share identical geometry (`22px` icon axis, `48px` label axis, `40px` tab rows, `10px` card radii, `3–4` column Essentials grid, and a `48px` two-column Essentials capsule at rest).
  - Mod-managed hover rail (`zen.layout.tweaks.hover-rail`) keeps `zen.view.sidebar-expanded = true` internally so inline tab/folder/workspace renaming and drag-to-split continue working in rail mode.
  - Auto-hides the pinned-tabs separator when unused, dims unloaded (`[pending="true"]`) tabs/Essentials/folders, and styles a tactile segmented Workspace Switcher pill in the footer.
- **Viewport, Split View, Glance & Chrome surfaces**
  - Square viewport corners with a `1px` sidebar-facing hairline, edge-to-edge 50/50 Split View seam with hover grabber and concentric split tab capsules, `12px` elevated Zen Glance sheet, frosted `#statuspanel` with CSS Anchor Positioning Findbar avoidance, floating `14px` Findbar, and cohesive light/dark tokens with `prefers-reduced-motion` and `forced-colors` support.
- **New Tab (`userContent.css`) polish**
  - Frosted-glass Customize button and floating personalization drawer (`dialog.customize-menu`), search handoff pill, shortcut tiles, weather card, legible wallpaper attribution, and collapsed empty corner wrappers.

---

## Requirements

- **Zen Browser `1.25b+`** (macOS or Windows)
- **Settings → Look and Feel → Multiple Toolbars** (`zen.view.use-single-toolbar = false`; Single Toolbar mode is intentionally excluded)

---

## Install (macOS & Windows)

### Option 1: Universal Installer Bundle (Recommended)

Download `zen-layout-tweaks.zip` from **GitHub Releases** (or build it locally with `python3 ./zen-layout export`), extract it, and **quit Zen Browser completely**:

- **macOS:** double-click **`Install-macOS.command`** *(if macOS warns on a downloaded script, right-click → Open or run `sh Install-macOS.command` in Terminal)*.
- **Windows:** double-click **`Install-Windows.bat`** *(or run `powershell -ExecutionPolicy Bypass -File .\scripts\install-windows.ps1`)*.

What the installer does automatically:
1. Detects your default Zen profile (or prompts if you have multiple).
2. Backs up existing profile files before changing anything.
3. Installs `chrome.css` into `<profile>/chrome/zen-themes/a54d5a88-64a6-44c3-b97d-71b713295c11/`.
4. Merges the mod into `<profile>/zen-themes.json` without disturbing other Zen Mods and rebuilds `<profile>/chrome/zen-themes.css` so changes apply immediately on launch.
5. Installs `<profile>/chrome/userContent.css` (pass `--skip-user-content` / `-SkipUserContent` to skip) and configures `<profile>/user.js` for Multiple Toolbars, the normal URL bar, and the other layout prefs.
6. Places Firefox's DevTools button on the navbar when that toolbar layout already exists. Other navbar buttons stay put. Uninstall leaves the button.

To remove cleanly, run **`Uninstall-macOS.command`** (macOS) or **`Uninstall-Windows.bat`** (Windows).

### Optional: 60px Hover Rail

Enable the boolean preference `zen.layout.tweaks.hover-rail = true` in `about:config` (keeps inline renaming and drag-to-split active). On macOS with the separate Zen Mouse Gestures AutoConfig installed, Zen's **Toggle Sidebar’s Width** shortcut also toggles between full width and the hover rail.

### Optional: Collapsible Top Toolbar (`zen.layout.tweaks.hide-toolbar`)

Enable `zen.layout.tweaks.hide-toolbar = true` in `about:config` to collapse the entire top strip (main toolbar + Bookmarks bar) and hide window controls for a full-bleed top edge while keeping `Cmd+L` address-bar focus working without shifting page bounds. On macOS with the AutoConfig script installed, `Cmd+B` toggles this pref directly.

---

## Development & Verification

### Export Universal Bundle

Runs on macOS, Linux, and Windows (Python 3.9+):

```sh
python3 ./zen-layout export
```

Generates `dist/zen-layout-tweaks/` and `dist/zen-layout-tweaks.zip`.

### Static & Installer Validation (All OSes)

```sh
python3 tests/validate.py
```

Checks CSS brace balance, `theme.json`, Python/JS/shell syntax, export archive contents & executable bits, and runs an end-to-end install/uninstall test on the current OS (macOS or Windows).

### Live Apply & Automated Layout Checks (macOS)

Requires Python 3.9+ and Zen Browser installed at `/Applications/Zen Browser.app`:

```sh
# Fast layout, hover-rail, rename, Library, and traffic-light check in a disposable Zen window
./zen-layout check --quick

# Full suite (includes macOS fullscreen, bookmarks hidden/visible, and workspace paint sampling)
./zen-layout check

# Compare toolbar paint against a previous revision
git show HEAD:chrome.css > /tmp/zen-layout-before.css
./zen-layout check --baseline /tmp/zen-layout-before.css --report /tmp/zen-layout-results.json
```

To stage and hot-reload into your live macOS Zen profile (keep Zen open; requires macOS Accessibility permission and Swift Command Line Tools; complete `about:config`'s first-use prompt once on a new profile):

```sh
./zen-layout status
./zen-layout apply
./zen-layout rollback
```

Pass `--profile "/path/to/profile"` to target a non-default profile. If `apply` detects externally edited installed CSS, review it via `status` and pass `--expect-installed <SHA256>` to replace it intentionally.

---

## Contributing & Agent Development

- See [CONTRIBUTING.md](./CONTRIBUTING.md) for pull request and testing guidelines.
- See [AGENTS.md](./AGENTS.md) for the `chrome.css` section map, cross-platform invariants, and verification workflow for coding agents.

## License

[MIT](./LICENSE)
