## Summary

- Describe what changed and why.

## Verification

- [ ] `python3 tests/validate.py` passed
- [ ] `./zen-layout check --quick` passed (on macOS, if `chrome.css` / `userContent.css` changed)
- [ ] Verified cross-platform `@media (-moz-platform: macos)` / `(-moz-platform: windows)` guards (no unguarded window-control overrides)
- [ ] Checked light & dark themes and `prefers-reduced-motion`

## Screenshots (if UI changed)

<!-- Attach before/after screenshots for visual changes -->
