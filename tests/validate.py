#!/usr/bin/env python3
"""Cross-platform static checks and end-to-end installer tests."""

import json
import os
from pathlib import Path
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True


def strip_css_comments_and_strings(text):
    out = []
    i = 0
    n = len(text)
    in_comment = False
    quote = None
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_comment:
            if ch == "*" and nxt == "/":
                in_comment = False
                i += 2
                continue
            i += 1
            continue
        if quote:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch == "/" and nxt == "*":
            in_comment = True
            i += 2
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            continue
        out.append(ch)
        i += 1
    if in_comment:
        raise AssertionError("Unclosed CSS block comment.")
    if quote:
        raise AssertionError(f"Unclosed CSS string literal ({quote}).")
    return "".join(out)


def check_css(path, *, require_platforms=False):
    text = path.read_text(encoding="utf-8")
    stripped = strip_css_comments_and_strings(text)
    opens = stripped.count("{")
    closes = stripped.count("}")
    if opens != closes:
        raise AssertionError(f"{path.name}: unbalanced braces ({opens} '{{' vs {closes} '}}').")
    if require_platforms:
        for plat in ("macos", "windows"):
            if f"@media (-moz-platform: {plat})" not in text:
                raise AssertionError(f"{path.name}: missing @media (-moz-platform: {plat}) block.")
    print(f"OK  CSS syntax ({path.name}, {opens} blocks)")


def check_metadata():
    meta = json.loads((ROOT / "theme.json").read_text(encoding="utf-8"))
    for key in ("id", "name", "description", "version"):
        if not meta.get(key):
            raise AssertionError(f"theme.json missing required field: {key}")
    prefs_path = ROOT / "preferences.json"
    if prefs_path.exists():
        prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
        if not isinstance(prefs, list):
            raise AssertionError("preferences.json must be a JSON array.")
    print(f"OK  Metadata (theme.json id={meta['id']})")
    return meta


def check_python():
    with tempfile.TemporaryDirectory() as tmp:
        for rel in ("zen-layout", "verify.py", "tests/validate.py"):
            src = ROOT / rel
            py_compile.compile(str(src), cfile=str(Path(tmp) / f"{src.name}.pyc"), doraise=True)
    print("OK  Python syntax (zen-layout, verify.py, tests/validate.py)")


def check_installers_static():
    ps1 = (ROOT / "installers" / "install-windows.ps1").read_text(encoding="utf-8")
    non_ascii = [c for c in ps1 if ord(c) > 127]
    if non_ascii:
        raise AssertionError(f"install-windows.ps1 contains non-ASCII characters: {non_ascii[:5]!r}")
    print("OK  PowerShell ASCII check (install-windows.ps1)")

    if sys.platform != "win32":
        for name in ("Install-macOS.command", "Uninstall-macOS.command"):
            subprocess.run(["sh", "-n", str(ROOT / "installers" / name)], check=True)
        print("OK  POSIX shell syntax (Install-macOS.command, Uninstall-macOS.command)")

    node = shutil.which("node")
    if node:
        subprocess.run([node, "--check", str(ROOT / "installers" / "install-macos.js")], check=True)
        subprocess.run(
            [
                node,
                "-e",
                "const fs = require('fs'); new Function('return (' + fs.readFileSync(process.argv[1], 'utf8') + ')')",
                str(ROOT / "verify.js"),
            ],
            check=True,
        )
        print("OK  JavaScript syntax (install-macos.js, verify.js)")

    pwsh = shutil.which("pwsh") or (shutil.which("powershell") if sys.platform == "win32" else None)
    if pwsh:
        ast_cmd = (
            "$tokens = $null; $errors = $null; "
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{ROOT / 'installers' / 'install-windows.ps1'}', "
            "[ref]$tokens, [ref]$errors); "
            "if ($errors -and $errors.Count -gt 0) { $errors | ForEach-Object { Write-Error $_.Message }; exit 1 }"
        )
        subprocess.run([pwsh, "-NoProfile", "-Command", ast_cmd], check=True)
        print(f"OK  PowerShell AST syntax ({Path(pwsh).name})")


def check_no_personal_paths():
    bad_patterns = (
        re.compile(r"/Users/(?!<|[A-Z]{2,}|you\b|username\b)[A-Za-z0-9._-]+/"),
        re.compile(r"C:\\Users\\(?!YOU\\|<|username\\)[A-Za-z0-9._-]+\\"),
    )
    tracked_files = [
        ROOT / "chrome.css",
        ROOT / "userContent.css",
        ROOT / "theme.json",
        ROOT / "zen-layout",
        ROOT / "verify.py",
        ROOT / "verify.js",
        ROOT / "reload.swift",
        ROOT / "README.md",
        ROOT / "AGENTS.md",
        ROOT / "CONTRIBUTING.md",
        *sorted((ROOT / "installers").glob("*")),
    ]
    for path in tracked_files:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pat in bad_patterns:
            match = pat.search(text)
            if match:
                raise AssertionError(f"{path.relative_to(ROOT)} contains hardcoded user path: {match.group(0)!r}")
    print("OK  No hardcoded personal paths")


def customization_state(prefs_path):
    text = prefs_path.read_text(encoding="utf-8")
    match = re.search(
        r'user_pref\(\s*"browser\.uiCustomization\.state"\s*,\s*"((?:\\.|[^"\\])*)"\s*\)\s*;',
        text,
    )
    assert match, "browser.uiCustomization.state missing from prefs.js"
    raw = match.group(1).encode("utf-8").decode("unicode_escape")
    state = json.loads(raw)
    assert isinstance(state["placements"]["nav-bar"], list)
    return state


def seed_mock_profile(prof):
    other_mod = prof / "chrome" / "zen-themes" / "other-mod-123"
    other_mod.mkdir(parents=True)
    (other_mod / "chrome.css").write_text("/* other mod */\n.other { color: red; }\n", encoding="utf-8")
    (prof / "zen-themes.json").write_text(
        json.dumps(
            {
                "other-mod-123": {
                    "id": "other-mod-123",
                    "name": "Other Mod",
                    "description": "Keeps working",
                    "author": "someone",
                    "version": "1.0.0",
                    "enabled": True,
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (prof / "user.js").write_text('user_pref("custom.user.pref", true);\n', encoding="utf-8")
    state = {
        "placements": {
            "nav-bar": ["back-button", "urlbar-container", "unified-extensions-button"],
            "toolbar-menubar": ["menubar-items"],
        },
        "seen": ["developer-button"],
    }
    encoded = json.dumps(state, separators=(",", ":")).replace("\\", "\\\\").replace('"', '\\"')
    (prof / "prefs.js").write_text(
        'user_pref("zen.view.use-single-toolbar", true);\n'
        f'user_pref("browser.uiCustomization.state", "{encoded}");\n',
        encoding="utf-8",
    )


def assert_installed_state(prof, bundle, mod_id, *, expect_in_titlebar):
    reg = json.loads((prof / "zen-themes.json").read_text(encoding="utf-8"))
    assert "other-mod-123" in reg and mod_id in reg, "zen-themes.json did not merge cleanly"
    assert reg[mod_id]["enabled"] is True
    combined = (prof / "chrome" / "zen-themes.css").read_text(encoding="utf-8")
    assert ".other { color: red; }" in combined, "Other mod missing from zen-themes.css"
    assert "Zen Layout Tweaks" in combined, "Mod missing from zen-themes.css"
    assert (prof / "chrome" / "zen-themes" / mod_id / "chrome.css").read_bytes() == (bundle / "chrome.css").read_bytes()
    if (bundle / "userContent.css").exists():
        assert (prof / "chrome" / "userContent.css").read_bytes() == (bundle / "userContent.css").read_bytes()
    ujs = (prof / "user.js").read_text(encoding="utf-8")
    assert 'user_pref("custom.user.pref", true);' in ujs, "Existing user.js pref was lost"
    assert ujs.count("BEGIN zen-layout-tweaks") == 1, "Duplicate managed block in user.js"
    if expect_in_titlebar:
        assert 'user_pref("browser.tabs.inTitlebar", 2);' in ujs
    for pref in (
        'user_pref("zen.view.use-single-toolbar", false);',
        'user_pref("zen.urlbar.behavior", "normal");',
        'user_pref("zen.view.compact.enable-at-startup", false);',
        'user_pref("zen.theme.content-element-separation", 0);',
    ):
        assert pref in ujs, f"Managed layout pref missing: {pref}"
    state = customization_state(prof / "prefs.js")
    navbar = state["placements"]["nav-bar"]
    assert navbar.index("developer-button") == navbar.index("unified-extensions-button") - 1
    assert "back-button" in navbar and "urlbar-container" in navbar
    assert navbar.count("developer-button") == 1
    assert state["placements"]["toolbar-menubar"] == ["menubar-items"]
    backups = list((prof / "chrome" / ".zen-layout-tweaks-backups").glob("*"))
    assert backups, "Expected profile backup to be created"


def assert_uninstalled_state(prof, mod_id):
    reg = json.loads((prof / "zen-themes.json").read_text(encoding="utf-8"))
    assert "other-mod-123" in reg and mod_id not in reg, "Uninstall did not cleanly update zen-themes.json"
    combined = (prof / "chrome" / "zen-themes.css").read_text(encoding="utf-8")
    assert ".other { color: red; }" in combined
    assert "Zen Layout Tweaks" not in combined
    assert not (prof / "chrome" / "zen-themes" / mod_id).exists()
    assert not (prof / "chrome" / "userContent.css").exists()
    ujs = (prof / "user.js").read_text(encoding="utf-8")
    assert ujs.strip() == 'user_pref("custom.user.pref", true);', f"Unexpected user.js after uninstall: {ujs!r}"
    assert customization_state(prof / "prefs.js")["placements"]["nav-bar"].count("developer-button") == 1


def check_export_and_native_installer(meta):
    mod_id = meta["id"]
    with tempfile.TemporaryDirectory(prefix="zen-layout-validate-") as tmp:
        tmp = Path(tmp)
        out_dir = tmp / "out"
        subprocess.run([sys.executable, str(ROOT / "zen-layout"), "export", "--out", str(out_dir)], check=True)
        zip_path = out_dir / "zen-layout-tweaks.zip"
        assert zip_path.is_file(), "Export zip was not created"

        expected_entries = {
            "zen-layout-tweaks/chrome.css",
            "zen-layout-tweaks/theme.json",
            "zen-layout-tweaks/Install-macOS.command",
            "zen-layout-tweaks/Uninstall-macOS.command",
            "zen-layout-tweaks/Install-Windows.bat",
            "zen-layout-tweaks/Uninstall-Windows.bat",
            "zen-layout-tweaks/README.txt",
            "zen-layout-tweaks/scripts/install-macos.js",
            "zen-layout-tweaks/scripts/install-windows.ps1",
        }
        if (ROOT / "userContent.css").exists():
            expected_entries.add("zen-layout-tweaks/userContent.css")
        if (ROOT / "preferences.json").exists():
            expected_entries.add("zen-layout-tweaks/preferences.json")

        with zipfile.ZipFile(zip_path) as archive:
            names = set(archive.namelist())
            missing = expected_entries - names
            assert not missing, f"Export zip missing entries: {sorted(missing)}"
            for cmd in (
                "zen-layout-tweaks/Install-macOS.command",
                "zen-layout-tweaks/Uninstall-macOS.command",
                "zen-layout-tweaks/scripts/install-macos.js",
            ):
                mode = (archive.getinfo(cmd).external_attr >> 16) & 0o777
                assert mode == 0o755, f"{cmd} expected mode 0755 in zip, got {oct(mode)}"
                raw = archive.read(cmd)
                assert b"\r\n" not in raw, f"{cmd} must use LF line endings"
            for win_file in (
                "zen-layout-tweaks/Install-Windows.bat",
                "zen-layout-tweaks/Uninstall-Windows.bat",
                "zen-layout-tweaks/scripts/install-windows.ps1",
            ):
                raw = archive.read(win_file)
                assert b"\r\n" in raw, f"{win_file} must use CRLF line endings"
        print("OK  Export zip contents, permissions, and line endings")

        extracted = tmp / "extracted"
        with zipfile.ZipFile(zip_path) as archive:
            for info in archive.infolist():
                target = extracted / info.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(info))
                mode = (info.external_attr >> 16) & 0o777
                if mode and sys.platform != "win32":
                    os.chmod(target, mode)
        bundle = extracted / "zen-layout-tweaks"

        if sys.platform == "darwin":
            prof = tmp / "profile-macos"
            seed_mock_profile(prof)
            env = {"PATH": "/usr/bin:/bin", "ZEN_LAYOUT_NO_PAUSE": "1"}
            res = subprocess.run(
                [str(bundle / "Install-macOS.command"), "--profile", str(prof), "--force"],
                capture_output=True, text=True, env=env, check=True,
            )
            assert "Single Toolbar mode is currently enabled" in res.stdout
            assert_installed_state(prof, bundle, mod_id, expect_in_titlebar=True)
            # Idempotent re-install
            subprocess.run(
                [str(bundle / "Install-macOS.command"), "--profile", str(prof), "--force"],
                capture_output=True, text=True, env=env, check=True,
            )
            assert_installed_state(prof, bundle, mod_id, expect_in_titlebar=True)
            # Clean uninstall
            subprocess.run(
                [str(bundle / "Uninstall-macOS.command"), "--profile", str(prof), "--force"],
                capture_output=True, text=True, env=env, check=True,
            )
            assert_uninstalled_state(prof, mod_id)
            print("OK  End-to-end macOS installer (install, re-install, uninstall)")
        elif sys.platform == "win32":
            prof = tmp / "profile-windows"
            seed_mock_profile(prof)
            ps = shutil.which("powershell") or shutil.which("pwsh")
            assert ps, "PowerShell not found on Windows"
            script = str(bundle / "scripts" / "install-windows.ps1")
            res = subprocess.run(
                [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-ProfilePath", str(prof), "-Force"],
                capture_output=True, text=True, check=True,
            )
            assert "Single Toolbar mode is currently enabled" in res.stdout
            assert_installed_state(prof, bundle, mod_id, expect_in_titlebar=True)
            # Idempotent re-install
            subprocess.run(
                [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-ProfilePath", str(prof), "-Force"],
                capture_output=True, text=True, check=True,
            )
            assert_installed_state(prof, bundle, mod_id, expect_in_titlebar=True)
            # Clean uninstall
            subprocess.run(
                [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-ProfilePath", str(prof), "-Uninstall", "-Force"],
                capture_output=True, text=True, check=True,
            )
            assert_uninstalled_state(prof, mod_id)
            print("OK  End-to-end Windows PowerShell installer (install, re-install, uninstall)")


def main():
    meta = check_metadata()
    check_css(ROOT / "chrome.css", require_platforms=True)
    if (ROOT / "userContent.css").exists():
        check_css(ROOT / "userContent.css", require_platforms=False)
    check_python()
    check_installers_static()
    check_no_personal_paths()
    check_export_and_native_installer(meta)
    print("\nAll validation checks passed.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        if exc.stdout:
            print(f"--- stdout ---\n{exc.stdout}", file=sys.stderr)
        if exc.stderr:
            print(f"--- stderr ---\n{exc.stderr}", file=sys.stderr)
        sys.exit(1)
    except (AssertionError, OSError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
