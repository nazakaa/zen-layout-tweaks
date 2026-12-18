Zen Layout Tweaks — Universal Install Guide (macOS & Windows)
=============================================================

This single bundle works on both macOS and Windows using the same
cross-platform chrome.css stylesheet.

macOS Quick Install
-------------------
1. Unzip this archive anywhere on your Mac.
2. Quit Zen Browser completely (Cmd+Q).
3. Double-click "Install-macOS.command".
   (If macOS blocks a downloaded script, right-click it -> Open, or run:
     sh Install-macOS.command
   in Terminal.)
4. Open Zen Browser.

To uninstall on macOS: double-click "Uninstall-macOS.command".

Windows Quick Install
---------------------
1. Extract this zip folder anywhere on your PC.
2. Quit Zen Browser completely.
3. Double-click "Install-Windows.bat" (or run in PowerShell:
     powershell -ExecutionPolicy Bypass -File .\scripts\install-windows.ps1
   ).
4. Open Zen Browser.

To uninstall on Windows: double-click "Uninstall-Windows.bat".

What the Installer Does
-----------------------
- Auto-detects your default Zen profile (or lets you pick if you have multiple).
- Backs up existing profile files before changing anything.
- Copies chrome.css (and optional preferences.json) into chrome/zen-themes/.
- Merges the mod into zen-themes.json without disturbing other Zen Mods.
- Rebuilds chrome/zen-themes.css so the mod is active on the very first launch.
- Installs chrome/userContent.css for New Tab styling and updates user.js
  (Multiple Toolbars, normal URL bar, and the other layout prefs).
- Places the built-in DevTools button on the navbar when a toolbar layout
  already exists. Other navbar buttons are left in place. Uninstall does
  not remove the button.

Recommended Zen Settings
------------------------
- Settings -> Look and Feel: select "Multiple Toolbars"
  (this mod intentionally skips Single Toolbar mode).
- Optional 60px Hover Rail: set boolean pref "zen.layout.tweaks.hover-rail"
  to true in about:config (or use Settings -> Zen Mods -> Zen Layout Tweaks
  if preferences.json is included).

Advanced CLI Options
--------------------
macOS:
  ./Install-macOS.command --profile "/path/to/profile"
  ./Install-macOS.command --skip-user-content
  ./Uninstall-macOS.command --profile "/path/to/profile"

Windows (PowerShell):
  .\scripts\install-windows.ps1 -ProfilePath "C:\Users\YOU\AppData\Roaming\zen\Profiles\xxxx.Default (release)"
  .\scripts\install-windows.ps1 -SkipUserContent
  .\scripts\install-windows.ps1 -Uninstall
