<#
.SYNOPSIS
  Install or uninstall the Zen Layout Tweaks mod on Windows.

.DESCRIPTION
  Installs chrome.css, preferences.json, and userContent.css into a Windows
  Zen Browser profile, registers the mod in zen-themes.json, rebuilds
  chrome\zen-themes.css so it takes effect immediately on next launch, and
  enables the required preferences in user.js.

.PARAMETER ProfilePath
  Explicit path to a Zen Browser profile directory. If omitted, the script
  auto-detects the default profile from %APPDATA%\zen\profiles.ini.

.PARAMETER Uninstall
  Remove Zen Layout Tweaks from the target profile and rebuild zen-themes.css.

.PARAMETER SkipUserContent
  Do not install chrome\userContent.css (New Tab styling).

.PARAMETER Force
  Proceed even if Zen Browser appears to be running.
#>
[CmdletBinding()]
param(
    [Alias('ProfileDir')]
    [string]$ProfilePath,
    [switch]$Uninstall,
    [switch]$SkipUserContent,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$UserJsBegin = '/* BEGIN zen-layout-tweaks */'
$UserJsEnd = '/* END zen-layout-tweaks */'
$ManagedUserJs = @(
    $UserJsBegin
    'user_pref("browser.tabs.inTitlebar", 2);'
    'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);'
    'user_pref("zen.view.use-single-toolbar", false);'
    'user_pref("zen.view.sidebar-expanded", true);'
    'user_pref("zen.urlbar.behavior", "normal");'
    'user_pref("zen.view.compact.enable-at-startup", false);'
    'user_pref("zen.view.compact.should-enable-at-startup", false);'
    'user_pref("zen.theme.content-element-separation", 0);'
    $UserJsEnd
) -join "`n"

function Get-FileSha256 {
    param([Parameter(Mandatory)][string]$Path)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $stream = [System.IO.File]::OpenRead($Path)
        try {
            $hash = $sha.ComputeHash($stream)
            return ([System.BitConverter]::ToString($hash) -replace '-', '')
        } finally {
            $stream.Dispose()
        }
    } finally {
        $sha.Dispose()
    }
}

function Read-Utf8Text {
    param([Parameter(Mandatory)][string]$Path)
    return [System.IO.File]::ReadAllText($Path, [System.Text.Encoding]::UTF8)
}

function Write-Utf8NoBom {
    param(
        [Parameter(Mandatory)][string]$Path,
        [Parameter(Mandatory)][string]$Content
    )
    $parent = Split-Path -Parent $Path
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    [System.IO.File]::WriteAllText($Path, $Content, $Utf8NoBom)
}

function Get-ObjProp {
    param(
        $Object,
        [Parameter(Mandatory)][string]$Name,
        $Default = $null
    )
    if ($null -eq $Object) { return $Default }
    $prop = $Object.PSObject.Properties[$Name]
    if ($null -eq $prop) { return $Default }
    return $prop.Value
}

function Parse-IniFile {
    param([Parameter(Mandatory)][string]$Path)
    $sections = [ordered]@{}
    $current = $null
    foreach ($rawLine in [System.IO.File]::ReadAllLines($Path, [System.Text.Encoding]::UTF8)) {
        $line = $rawLine.Trim()
        if (-not $line -or $line.StartsWith(';') -or $line.StartsWith('#')) { continue }
        if ($line -match '^\[(.+)\]$') {
            $current = $Matches[1].Trim()
            if (-not $sections.Contains($current)) {
                $sections[$current] = [ordered]@{}
            }
            continue
        }
        if ($null -ne $current -and $line -match '^([^=]+)=(.*)$') {
            $sections[$current][$Matches[1].Trim()] = $Matches[2].Trim()
        }
    }
    return $sections
}

function Resolve-IniProfilePath {
    param(
        [Parameter(Mandatory)][string]$BaseDir,
        [Parameter(Mandatory)][string]$RawPath,
        [bool]$IsRelative = $true
    )
    $normalized = $RawPath -replace '/', '\'
    if ($IsRelative) {
        return Join-Path $BaseDir $normalized
    }
    return $normalized
}

function Resolve-ZenProfile {
    param([string]$ExplicitPath)

    if ($ExplicitPath) {
        if (-not (Test-Path -LiteralPath $ExplicitPath -PathType Container)) {
            throw "Profile directory not found: $ExplicitPath"
        }
        return (Resolve-Path -LiteralPath $ExplicitPath).Path
    }

    $zenDir = Join-Path $env:APPDATA 'zen'
    $profilesIni = Join-Path $zenDir 'profiles.ini'
    if (-not (Test-Path -LiteralPath $profilesIni -PathType Leaf)) {
        throw "Could not find Zen Browser profiles at '$profilesIni'. Launch Zen Browser once first, or pass -ProfilePath `"C:\path\to\profile`"."
    }

    $ini = Parse-IniFile -Path $profilesIni

    # 1. Check [Install*] Default entries first (matches Zen's active install default).
    $installDefaults = New-Object System.Collections.Generic.List[string]
    foreach ($sectionName in $ini.Keys) {
        if ($sectionName -like 'Install*' -and $ini[$sectionName].Contains('Default')) {
            $candidate = Resolve-IniProfilePath -BaseDir $zenDir -RawPath $ini[$sectionName]['Default'] -IsRelative $true
            if (Test-Path -LiteralPath $candidate -PathType Container) {
                $resolved = (Resolve-Path -LiteralPath $candidate).Path
                if (-not $installDefaults.Contains($resolved)) {
                    $installDefaults.Add($resolved)
                }
            }
        }
    }
    if ($installDefaults.Count -eq 1) {
        return $installDefaults[0]
    }

    # 2. Collect [Profile*] entries as fallback.
    $profiles = New-Object System.Collections.Generic.List[object]
    foreach ($sectionName in $ini.Keys) {
        if ($sectionName -like 'Profile*' -and $ini[$sectionName].Contains('Path')) {
            $isRel = $true
            if ($ini[$sectionName].Contains('IsRelative')) {
                $isRel = ($ini[$sectionName]['IsRelative'] -ne '0')
            }
            $candidate = Resolve-IniProfilePath -BaseDir $zenDir -RawPath $ini[$sectionName]['Path'] -IsRelative $isRel
            if (Test-Path -LiteralPath $candidate -PathType Container) {
                $name = if ($ini[$sectionName].Contains('Name')) { $ini[$sectionName]['Name'] } else { Split-Path -Leaf $candidate }
                $isDefault = ($ini[$sectionName].Contains('Default') -and $ini[$sectionName]['Default'] -eq '1')
                $profiles.Add([PSCustomObject]@{
                    Name      = $name
                    Path      = (Resolve-Path -LiteralPath $candidate).Path
                    IsDefault = $isDefault
                })
            }
        }
    }

    if ($profiles.Count -eq 0) {
        throw "No existing Zen profile directories found in '$profilesIni'. Pass -ProfilePath explicitly."
    }
    if ($profiles.Count -eq 1) {
        return $profiles[0].Path
    }

    $markedDefaults = @($profiles | Where-Object { $_.IsDefault })
    if ($markedDefaults.Count -eq 1) {
        return $markedDefaults[0].Path
    }

    if (-not [Environment]::UserInteractive -or [Console]::IsInputRedirected) {
        $list = ($profiles | ForEach-Object { "  - $($_.Name): $($_.Path)" }) -join "`n"
        throw "Multiple Zen profiles found. Re-run with -ProfilePath:`n$list"
    }

    Write-Host ''
    Write-Host 'Multiple Zen profiles found:' -ForegroundColor Yellow
    for ($i = 0; $i -lt $profiles.Count; $i++) {
        Write-Host ("  [{0}] {1}  ({2})" -f ($i + 1), $profiles[$i].Name, $profiles[$i].Path)
    }
    while ($true) {
        $choice = Read-Host "Select profile number (1-$($profiles.Count))"
        $idx = 0
        if ([int]::TryParse($choice, [ref]$idx) -and $idx -ge 1 -and $idx -le $profiles.Count) {
            return $profiles[$idx - 1].Path
        }
        Write-Host 'Invalid selection. Try again.' -ForegroundColor Red
    }
}

function Test-ZenRunning {
    param([Parameter(Mandatory)][string]$TargetProfile)
    $proc = Get-Process -Name 'zen' -ErrorAction SilentlyContinue
    if ($proc) { return $true }
    $lockPath = Join-Path $TargetProfile 'parent.lock'
    if (Test-Path -LiteralPath $lockPath) {
        try {
            $stream = [System.IO.File]::Open($lockPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
            $stream.Close()
        } catch {
            return $true
        }
    }
    return $false
}

function Ensure-ZenClosed {
    param([Parameter(Mandatory)][string]$TargetProfile)
    if ($Force) { return }
    while (Test-ZenRunning -TargetProfile $TargetProfile) {
        if (-not [Environment]::UserInteractive -or [Console]::IsInputRedirected) {
            throw 'Zen Browser appears to be running. Close Zen Browser completely and re-run (or pass -Force).'
        }
        Write-Host ''
        Write-Host 'Zen Browser is currently running.' -ForegroundColor Yellow
        Write-Host 'Close all Zen Browser windows so Zen does not overwrite zen-themes.json on exit.'
        $reply = Read-Host 'Press Enter once Zen is closed (or type Q to cancel)'
        if ($reply -match '^[qQ]') {
            throw 'Cancelled by user.'
        }
    }
}

function Backup-IfExists {
    param(
        [Parameter(Mandatory)][string]$SourceFile,
        [Parameter(Mandatory)][string]$BackupDir,
        [Parameter(Mandatory)][string]$BackupName
    )
    if (Test-Path -LiteralPath $SourceFile -PathType Leaf) {
        if (-not (Test-Path -LiteralPath $BackupDir)) {
            New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
        }
        Copy-Item -LiteralPath $SourceFile -Destination (Join-Path $BackupDir $BackupName) -Force
        return $true
    }
    return $false
}

function Read-ThemesRegistry {
    param([Parameter(Mandatory)][string]$RegistryPath)
    if (-not (Test-Path -LiteralPath $RegistryPath -PathType Leaf)) {
        return [PSCustomObject]@{}
    }
    $raw = (Read-Utf8Text -Path $RegistryPath).Trim()
    if (-not $raw) {
        return [PSCustomObject]@{}
    }
    $parsed = $raw | ConvertFrom-Json
    if ($null -eq $parsed) {
        return [PSCustomObject]@{}
    }
    return $parsed
}

function Rebuild-ZenThemesCss {
    param(
        [Parameter(Mandatory)][string]$TargetProfile,
        [Parameter(Mandatory)]$Registry
    )
    $themesRoot = Join-Path (Join-Path $TargetProfile 'chrome') 'zen-themes'
    $outPath = Join-Path (Join-Path $TargetProfile 'chrome') 'zen-themes.css'
    $timestamp = [DateTime]::Now.ToString('F', [System.Globalization.CultureInfo]::InvariantCulture)

    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append("/* Zen Mods - Generated by ZenMods.`n")
    [void]$sb.Append("* FILE GENERATED AT: $timestamp`n")
    [void]$sb.Append("* DO NOT EDIT THIS FILE DIRECTLY!`n")
    [void]$sb.Append("* Your changes will be overwritten.`n")
    [void]$sb.Append("* Instead, go to the preferences and edit the mods there.`n")
    [void]$sb.Append("*/`n")

    foreach ($prop in @($Registry.PSObject.Properties)) {
        $mod = $prop.Value
        if ($null -eq $mod) { continue }
        $enabled = Get-ObjProp -Object $mod -Name 'enabled' -Default $true
        if ($enabled -eq $false) { continue }

        $id = Get-ObjProp -Object $mod -Name 'id' -Default $prop.Name
        if (-not $id) { continue }
        $cssFile = Join-Path (Join-Path $themesRoot $id) 'chrome.css'
        if (-not (Test-Path -LiteralPath $cssFile -PathType Leaf)) { continue }

        $name = Get-ObjProp -Object $mod -Name 'name' -Default $id
        $desc = Get-ObjProp -Object $mod -Name 'description' -Default ''
        $author = Get-ObjProp -Object $mod -Name 'author' -Default 'local'

        [void]$sb.Append("`n/* Name: $name */`n")
        [void]$sb.Append("/* Description: $desc */`n")
        [void]$sb.Append("/* Author: @$author */`n")
        [void]$sb.Append((Read-Utf8Text -Path $cssFile))
    }

    [void]$sb.Append("`n/* End of Zen Mods */`n")
    Write-Utf8NoBom -Path $outPath -Content $sb.ToString()
}

function Unescape-UserPrefString {
    param([Parameter(Mandatory)][string]$Value)
    $builder = New-Object System.Text.StringBuilder
    for ($i = 0; $i -lt $Value.Length; $i++) {
        if ($Value[$i] -eq [char]92 -and ($i + 1) -lt $Value.Length) {
            $next = $Value[$i + 1]
            if ($next -eq [char]92 -or $next -eq [char]34) {
                [void]$builder.Append($next)
                $i++
                continue
            }
            if ($next -eq [char]110) {
                [void]$builder.Append([char]10)
                $i++
                continue
            }
            if ($next -eq [char]114) {
                [void]$builder.Append([char]13)
                $i++
                continue
            }
        }
        [void]$builder.Append($Value[$i])
    }
    return $builder.ToString()
}

function Escape-UserPrefString {
    param([Parameter(Mandatory)][string]$Value)
    return ($Value.Replace('\', '\\').Replace('"', '\"').Replace("`r", '\r').Replace("`n", '\n'))
}

function Insert-DeveloperButton {
    param([Parameter(Mandatory)][string]$JsonText)
    $keyAt = $JsonText.IndexOf('"nav-bar"')
    if ($keyAt -lt 0) { return $null }
    $bracket = $JsonText.IndexOf('[', $keyAt + 9)
    if ($bracket -lt 0) { return $null }
    $depth = 0
    $inString = $false
    $escaped = $false
    $end = -1
    for ($i = $bracket; $i -lt $JsonText.Length; $i++) {
        $ch = $JsonText[$i]
        if ($inString) {
            if ($escaped) { $escaped = $false; continue }
            if ($ch -eq [char]92) { $escaped = $true; continue }
            if ($ch -eq [char]34) { $inString = $false }
            continue
        }
        if ($ch -eq [char]34) { $inString = $true; continue }
        if ($ch -eq [char]91) { $depth++ }
        elseif ($ch -eq [char]93) {
            $depth--
            if ($depth -eq 0) { $end = $i; break }
        }
    }
    if ($end -lt 0) { return $null }
    $arrayText = $JsonText.Substring($bracket, $end - $bracket + 1)
    $parsed = $arrayText | ConvertFrom-Json
    if ($null -eq $parsed) { $items = @() } else { $items = @($parsed) }
    if ($items -contains 'developer-button') { return $null }
    $at = [array]::IndexOf($items, 'unified-extensions-button')
    $next = New-Object System.Collections.Generic.List[string]
    if ($at -lt 0) {
        foreach ($item in $items) { [void]$next.Add([string]$item) }
        [void]$next.Add('developer-button')
    } else {
        for ($i = 0; $i -lt $items.Length; $i++) {
            if ($i -eq $at) { [void]$next.Add('developer-button') }
            [void]$next.Add([string]$items[$i])
        }
    }
    $encoded = ($next | ForEach-Object { '"' + $_.Replace('\', '\\').Replace('"', '\"') + '"' }) -join ','
    return $JsonText.Substring(0, $bracket) + '[' + $encoded + ']' + $JsonText.Substring($end + 1)
}

function Update-CustomizationText {
    param([Parameter(Mandatory)][string]$Text)
    $pattern = '(?m)^(\s*user_pref\(\s*"browser\.uiCustomization\.state"\s*,\s*")((?:\\.|[^"\\])*)("\s*\)\s*;)'
    $match = [regex]::Match($Text, $pattern)
    if (-not $match.Success) { return $null }
    $nextJson = Insert-DeveloperButton -JsonText (Unescape-UserPrefString -Value $match.Groups[2].Value)
    if ($null -eq $nextJson) { return $null }
    return $Text.Substring(0, $match.Index) + $match.Groups[1].Value + (Escape-UserPrefString -Value $nextJson) + $match.Groups[3].Value + $Text.Substring($match.Index + $match.Length)
}

function Add-DeveloperButtonToFile {
    param([Parameter(Mandatory)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    $current = Read-Utf8Text -Path $Path
    $next = Update-CustomizationText -Text $current
    if ($null -eq $next -or $next -eq $current) { return $false }
    Write-Utf8NoBom -Path $Path -Content $next
    return $true
}

function Update-UserJs {
    param(
        [Parameter(Mandatory)][string]$UserJsPath,
        [switch]$RemoveOnly
    )
    $existing = if (Test-Path -LiteralPath $UserJsPath -PathType Leaf) {
        Read-Utf8Text -Path $UserJsPath
    } else {
        ''
    }

    $pattern = "(?s)\r?\n?" + [regex]::Escape($UserJsBegin) + ".*?" + [regex]::Escape($UserJsEnd) + "\r?\n?"
    $cleaned = [regex]::Replace($existing, $pattern, "`n").Trim("`r", "`n")

    if ($RemoveOnly) {
        if (-not $cleaned) {
            if (Test-Path -LiteralPath $UserJsPath -PathType Leaf) {
                Remove-Item -LiteralPath $UserJsPath -Force
            }
        } else {
            Write-Utf8NoBom -Path $UserJsPath -Content ($cleaned + "`n")
        }
        return
    }

    $next = if ($cleaned) {
        $cleaned + "`n`n" + $ManagedUserJs + "`n"
    } else {
        $ManagedUserJs + "`n"
    }
    Write-Utf8NoBom -Path $UserJsPath -Content $next
}

# --- Main ---

$bundleDir = $PSScriptRoot
if (-not (Test-Path -LiteralPath (Join-Path $bundleDir 'theme.json') -PathType Leaf)) {
    $parentDir = Split-Path -Parent $PSScriptRoot
    if ($parentDir -and (Test-Path -LiteralPath (Join-Path $parentDir 'theme.json') -PathType Leaf)) {
        $bundleDir = $parentDir
    }
}
$themeJsonSource = Join-Path $bundleDir 'theme.json'
$chromeCssSource = Join-Path $bundleDir 'chrome.css'
$prefsJsonSource = Join-Path $bundleDir 'preferences.json'
$userContentSource = Join-Path $bundleDir 'userContent.css'

if (-not (Test-Path -LiteralPath $themeJsonSource -PathType Leaf)) {
    throw "Missing theme.json in bundle directory (expected: $themeJsonSource)."
}
$themeMeta = (Read-Utf8Text -Path $themeJsonSource) | ConvertFrom-Json
$modId = Get-ObjProp -Object $themeMeta -Name 'id'
if (-not $modId) {
    throw 'theme.json is missing required "id" field.'
}

$targetProfile = Resolve-ZenProfile -ExplicitPath $ProfilePath
Write-Host "Target Zen profile: $targetProfile" -ForegroundColor Cyan

Ensure-ZenClosed -TargetProfile $targetProfile

$chromeDir = Join-Path $targetProfile 'chrome'
$modDir = Join-Path (Join-Path $chromeDir 'zen-themes') $modId
$registryPath = Join-Path $targetProfile 'zen-themes.json'
$zenThemesCssPath = Join-Path $chromeDir 'zen-themes.css'
$userContentTarget = Join-Path $chromeDir 'userContent.css'
$userJsTarget = Join-Path $targetProfile 'user.js'

$backupStamp = [DateTime]::Now.ToString('yyyyMMdd-HHmmss')
$backupDir = Join-Path (Join-Path $chromeDir '.zen-layout-tweaks-backups') $backupStamp
$backedUp = $false
$backedUp = (Backup-IfExists -SourceFile (Join-Path $modDir 'chrome.css') -BackupDir $backupDir -BackupName 'chrome.css') -or $backedUp
$backedUp = (Backup-IfExists -SourceFile (Join-Path $modDir 'preferences.json') -BackupDir $backupDir -BackupName 'preferences.json') -or $backedUp
$backedUp = (Backup-IfExists -SourceFile $registryPath -BackupDir $backupDir -BackupName 'zen-themes.json') -or $backedUp
$backedUp = (Backup-IfExists -SourceFile $zenThemesCssPath -BackupDir $backupDir -BackupName 'zen-themes.css') -or $backedUp
$backedUp = (Backup-IfExists -SourceFile $userContentTarget -BackupDir $backupDir -BackupName 'userContent.css') -or $backedUp
$backedUp = (Backup-IfExists -SourceFile $userJsTarget -BackupDir $backupDir -BackupName 'user.js') -or $backedUp

$registry = Read-ThemesRegistry -RegistryPath $registryPath

if ($Uninstall) {
    $registry.PSObject.Properties.Remove($modId)
    Write-Utf8NoBom -Path $registryPath -Content (($registry | ConvertTo-Json -Depth 20) + "`n")

    if (Test-Path -LiteralPath $modDir) {
        Remove-Item -LiteralPath $modDir -Recurse -Force
    }

    Rebuild-ZenThemesCss -TargetProfile $targetProfile -Registry $registry
    Update-UserJs -UserJsPath $userJsTarget -RemoveOnly

    if ((Test-Path -LiteralPath $userContentTarget -PathType Leaf) -and (Test-Path -LiteralPath $userContentSource -PathType Leaf)) {
        $installedHash = Get-FileSha256 -Path $userContentTarget
        $bundledHash = Get-FileSha256 -Path $userContentSource
        if ($installedHash -eq $bundledHash) {
            Remove-Item -LiteralPath $userContentTarget -Force
            Write-Host 'Removed chrome\userContent.css (matched bundled file).'
        } else {
            Write-Host 'Kept chrome\userContent.css because it differs from the bundled version.' -ForegroundColor Yellow
        }
    }

    Write-Host ''
    Write-Host 'Zen Layout Tweaks has been uninstalled.' -ForegroundColor Green
    if ($backedUp) {
        Write-Host "Backup saved to: $backupDir" -ForegroundColor DarkGray
    }
    Write-Host 'You can now launch Zen Browser.'
    exit 0
}

# --- Install ---

if (-not (Test-Path -LiteralPath $chromeCssSource -PathType Leaf)) {
    throw "Missing chrome.css next to install-windows.ps1 (expected: $chromeCssSource)."
}

New-Item -ItemType Directory -Path $modDir -Force | Out-Null
Copy-Item -LiteralPath $chromeCssSource -Destination (Join-Path $modDir 'chrome.css') -Force

$installedModPrefs = $false
$modPrefsTarget = Join-Path $modDir 'preferences.json'
if (Test-Path -LiteralPath $prefsJsonSource -PathType Leaf) {
    Copy-Item -LiteralPath $prefsJsonSource -Destination $modPrefsTarget -Force
    $installedModPrefs = $true
} elseif (Test-Path -LiteralPath $modPrefsTarget -PathType Leaf) {
    Remove-Item -LiteralPath $modPrefsTarget -Force
}

$installedUserContent = $false
if (-not $SkipUserContent -and (Test-Path -LiteralPath $userContentSource -PathType Leaf)) {
    Copy-Item -LiteralPath $userContentSource -Destination $userContentTarget -Force
    $installedUserContent = $true
}

# Merge mod metadata into zen-themes.json while preserving all other installed Zen Mods.
$entry = [PSCustomObject]@{}
foreach ($p in @($themeMeta.PSObject.Properties)) {
    $entry | Add-Member -NotePropertyName $p.Name -NotePropertyValue $p.Value -Force
}
$entry | Add-Member -NotePropertyName 'enabled' -NotePropertyValue $true -Force
$registry.PSObject.Properties.Remove($modId)
$registry | Add-Member -NotePropertyName $modId -NotePropertyValue $entry -Force
Write-Utf8NoBom -Path $registryPath -Content (($registry | ConvertTo-Json -Depth 20) + "`n")

Rebuild-ZenThemesCss -TargetProfile $targetProfile -Registry $registry
Update-UserJs -UserJsPath $userJsTarget

$prefsJsPath = Join-Path $targetProfile 'prefs.js'
$backedUp = (Backup-IfExists -SourceFile $prefsJsPath -BackupDir $backupDir -BackupName 'prefs.js') -or $backedUp
$placedInPrefs = Add-DeveloperButtonToFile -Path $prefsJsPath
$placedInUserJs = Add-DeveloperButtonToFile -Path $userJsTarget
$placedDevtools = $placedInPrefs -or $placedInUserJs

Write-Host ''
Write-Host 'Zen Layout Tweaks installed successfully!' -ForegroundColor Green
Write-Host "  Mod folder:     $modDir"
Write-Host "  Registry:       $registryPath"
Write-Host "  Combined CSS:   $zenThemesCssPath"
if ($installedUserContent) {
    Write-Host "  New Tab CSS:    $userContentTarget"
}
Write-Host "  Preferences:    $userJsTarget"
if ($placedDevtools) {
    Write-Host '  DevTools button: placed on the toolbar'
}
if ($backedUp) {
    Write-Host "  Backup saved:   $backupDir" -ForegroundColor DarkGray
}

# Check prefs.js for any conflicting Zen settings and inform the user.
if (Test-Path -LiteralPath $prefsJsPath -PathType Leaf) {
    $prefsText = Read-Utf8Text -Path $prefsJsPath
    if ($prefsText -match '(?m)^\s*user_pref\(\s*"zen\.view\.use-single-toolbar"\s*,\s*true\s*\)\s*;') {
        Write-Host ''
        Write-Host 'Note: Single Toolbar mode is currently enabled in prefs.js.' -ForegroundColor Yellow
        Write-Host 'user.js will switch this profile to Multiple Toolbars on next launch.'
    }
    if ($prefsText -match '(?m)^\s*user_pref\(\s*"browser\.tabs\.inTitlebar"\s*,\s*0\s*\)\s*;') {
        Write-Host ''
        Write-Host 'Note: browser.tabs.inTitlebar is set to 0 in this profile.' -ForegroundColor Yellow
        Write-Host 'Enable the integrated titlebar (browser.tabs.inTitlebar = 1 or 2) in about:config for the full-width top toolbar.'
    }
}

Write-Host ''
Write-Host 'Next steps:' -ForegroundColor Cyan
Write-Host '  1. Launch Zen Browser.'
Write-Host '  2. In Settings -> Look and Feel, make sure Multiple Toolbars layout is selected.'
if ($installedModPrefs) {
    Write-Host '  3. Optional: In Settings -> Zen Mods -> Zen Layout Tweaks, toggle the 60px Hover Rail.'
} else {
    Write-Host '  3. Optional: Set zen.layout.tweaks.hover-rail = true in about:config for the 60px Hover Rail.'
}
