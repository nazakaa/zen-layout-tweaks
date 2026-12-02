# Zen Layout Tweaks

The local Zen mod controls the compact address bar, toast placement, page edges, sidebar layout, and Library animation. In Zen, use **Settings → Zen Mods → Zen Layout Tweaks** to switch it on or off. New Tab settings, keyboard shortcuts, and the Zen Mouse Gestures helper have their own settings.

## Layout behavior

- The toolbar is the full-width strip (`36px` tall) with navigation controls on the left, a centered inline address field (`max-width: min(720px, 56vw)`), and muted-at-rest extension/utility controls on the right. Focusing or typing in the address field keeps the input text steady with `0px` horizontal/vertical shift; blank/New Tab pages replace the disabled chain-link icon with a search glass.
- Zen paints the toolbar and docked sidebar with the workspace theme plus an OKLCH top-right atmospheric harmony layer inside `#zen-browser-background` (softening procedural `tweed`/`denim` grain noise). The floating sidebar mirrors `#zen-browser-background` directly via `-moz-element(#zen-browser-background)`, covering the page while keeping page bounds fixed on hover.
- Both sidebars start below the toolbar and the bookmarks bar when visible. Hover and the Compact Mode command each close the floating sidebar without leaving a painted sliver.
- In docked mode, the web viewport `.browserSidebarContainer` uses a `9px` inner corner on the sidebar-facing seam with a subtle `1px` top and sidebar hairline (while keeping `#zen-tabbox-wrapper` bounds fixed at `margin: 0`). In Compact Mode, the viewport uses square corners and a top-only `1px` hairline.
- Expanded sidebar (`220px`) styles `36px` Essential cards (`2×2` grid), smooth `28px` right-edge fade masks on overflowing tab titles, a full-width `192px` pinned separator (revealing `Clear` on hover), and a segmented `Personal | Work` Workspace Switcher pill in the footer.
- Collapsed sidebar (`60px`) groups Essentials into a compact `48×56px` `2×2` capsule, suppresses corner `Close tab` misclick overlays, and renders a horizontal pill/dot Workspace Switcher capsule.
- `userContent.css` (deployed to `<profile>/chrome/userContent.css`) replaces the New Tab page's bright `#91b6e8` `Customize` FAB with dark frosted glass, adds legibility protection to wallpaper photo attribution, and collapses empty `150×136px` corner widget wrappers.

## Edit and apply

Run the commands from this folder with Python 3.9 or later. `chrome.css` here is the source. For an existing manual install, run `./zen-layout status` to see which profile the command will use and whether its installed CSS matches. Run `./zen-layout apply` once with matching files to establish the first revision before editing.

```sh
./zen-layout check --quick
./zen-layout apply
```

Keep the target profile open while applying. The command backs up its installed mod CSS, stages the workspace version, and briefly opens a temporary Advanced Preferences tab to trigger Zen's native mod reload. It closes that tab and waits for Zen to regenerate `chrome/zen-themes.css` with the staged revision. The command uses macOS Accessibility and Swift from the Command Line Tools. If macOS blocks UI access, enable Accessibility for the app running the command and retry. On a new Zen profile, complete the first-use screen in `about:config` once if prompted.

Pass `--profile "/path/to/profile"` to `status`, `apply`, or `rollback` to choose another profile. By default the commands use the unique installation default in Zen's `profiles.ini`. If apply detects different installed CSS, review it using the path from `status`. Use `apply --expect-installed SHA256` to replace those exact bytes once you have reviewed them. If reload times out, repeat the same command to retry.

## Verify

`./zen-layout check --quick` opens a disposable Zen window, verifies that Zen loaded the current revision, and checks toolbar position, page bounds, and sidebar motion with the expanded sidebar and bookmarks visible. Use it while iterating on an edit.

`./zen-layout check` opens a disposable Zen window, temporarily enters macOS fullscreen, and closes that instance when finished. It records motion for the expanded sidebar and icon rail with bookmarks hidden and visible, checks that hover keeps the page fixed, and samples two workspace gradients over contrasting page colors in windowed and fullscreen modes. It exits with a nonzero status if a check fails.

For changes to sidebar paint, capture a baseline file before editing and compare the toolbar with it:

```sh
git show HEAD:chrome.css > /tmp/zen-layout-before.css
# Edit chrome.css.
./zen-layout check --baseline /tmp/zen-layout-before.css --report /tmp/zen-layout-results.json
```

The report includes frame measurements and sampled colors. Use a baseline with the same toolbar dimensions for paint comparisons. Run the checker while the Mac is unlocked so the disposable window can paint its animation frames.

## Local history

Commit working changes from this folder after checking them. The Git history tracks the stylesheet, mod metadata, tooling, and docs. Zen profiles, deployment backups, and the pre-migration checkpoint live outside this repository.

## Rollback

`./zen-layout rollback` restores the installed CSS saved immediately before the last deployment and reloads it through the same workflow. The backups live in `.zen-layout-tweaks` beside the installed mod stylesheet. Rollback writes only the mod stylesheet and its deployment records.

The adjacent **Zen Layout Checkpoint** contains the older pre-migration configuration. To restore that stylesheet setup, switch off the mod, quit Zen, and restore the checkpoint's `chrome/userChrome.css` into the target profile's `chrome/` folder. Relaunch Zen.
