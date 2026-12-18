#!/usr/bin/osascript -l JavaScript
"use strict";

ObjC.import("Foundation");
ObjC.import("stdlib");

const fm = $.NSFileManager.defaultManager;
const USER_JS_BEGIN = "/* BEGIN zen-layout-tweaks */";
const USER_JS_END = "/* END zen-layout-tweaks */";
const MANAGED_USER_JS = [
  USER_JS_BEGIN,
  'user_pref("browser.tabs.inTitlebar", 2);',
  'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);',
  'user_pref("zen.view.use-single-toolbar", false);',
  'user_pref("zen.view.sidebar-expanded", true);',
  'user_pref("zen.urlbar.behavior", "normal");',
  'user_pref("zen.view.compact.enable-at-startup", false);',
  'user_pref("zen.view.compact.should-enable-at-startup", false);',
  'user_pref("zen.theme.content-element-separation", 0);',
  USER_JS_END,
].join("\n");

function writeOut(text) {
  const data = $(String(text)).dataUsingEncoding($.NSUTF8StringEncoding);
  $.NSFileHandle.fileHandleWithStandardOutput.writeData(data);
}

function writeErr(text) {
  const data = $(String(text)).dataUsingEncoding($.NSUTF8StringEncoding);
  $.NSFileHandle.fileHandleWithStandardError.writeData(data);
}

function println(text) {
  writeOut((text === undefined ? "" : String(text)) + "\n");
}

function isInteractive() {
  return $.isatty(0) === 1;
}

function promptLine(promptText) {
  writeOut(promptText);
  const stdin = $.NSFileHandle.fileHandleWithStandardInput;
  const bytes = [];
  while (true) {
    const chunk = stdin.readDataOfLength(1);
    if (!chunk || chunk.length === 0) break;
    const str = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(chunk, $.NSUTF8StringEncoding));
    if (str === "\n") break;
    if (str !== "\r") bytes.push(str);
  }
  return bytes.join("");
}

function joinPath() {
  const parts = Array.prototype.slice.call(arguments);
  let out = String(parts[0] || "");
  for (let i = 1; i < parts.length; i++) {
    const part = String(parts[i] || "").replace(/^\/+/, "");
    if (!part) continue;
    out = out.replace(/\/+$/, "") + "/" + part;
  }
  return out;
}

function dirname(p) {
  return ObjC.unwrap($(p).stringByDeletingLastPathComponent);
}

function basename(p) {
  return ObjC.unwrap($(p).lastPathComponent);
}

function expandPath(p) {
  return ObjC.unwrap($(p).stringByExpandingTildeInPath.stringByStandardizingPath);
}

function existsDir(p) {
  const isDir = Ref();
  const ok = fm.fileExistsAtPathIsDirectory(p, isDir);
  return Boolean(ok && isDir[0]);
}

function existsFile(p) {
  const isDir = Ref();
  const ok = fm.fileExistsAtPathIsDirectory(p, isDir);
  return Boolean(ok && !isDir[0]);
}

function mkdirp(p) {
  const err = Ref();
  const ok = fm.createDirectoryAtPathWithIntermediateDirectoriesAttributesError(p, true, $(), err);
  if (!ok) {
    throw new Error("Failed to create directory " + p + ": " + ObjC.unwrap(err[0].localizedDescription));
  }
}

function readUtf8(p) {
  const err = Ref();
  const content = $.NSString.stringWithContentsOfFileEncodingError(p, $.NSUTF8StringEncoding, err);
  if (!content || content.isNil()) {
    throw new Error("Failed to read " + p + ": " + ObjC.unwrap(err[0].localizedDescription));
  }
  return ObjC.unwrap(content);
}

function writeUtf8(p, content) {
  mkdirp(dirname(p));
  const err = Ref();
  const ok = $(content).writeToFileAtomicallyEncodingError(p, true, $.NSUTF8StringEncoding, err);
  if (!ok) {
    throw new Error("Failed to write " + p + ": " + ObjC.unwrap(err[0].localizedDescription));
  }
}

function copyFileOverwrite(src, dest) {
  mkdirp(dirname(dest));
  if (existsFile(dest) || existsDir(dest)) {
    const rmErr = Ref();
    if (!fm.removeItemAtPathError(dest, rmErr)) {
      throw new Error("Failed to replace " + dest + ": " + ObjC.unwrap(rmErr[0].localizedDescription));
    }
  }
  const err = Ref();
  if (!fm.copyItemAtPathToPathError(src, dest, err)) {
    throw new Error("Failed to copy " + src + " to " + dest + ": " + ObjC.unwrap(err[0].localizedDescription));
  }
}

function removePath(p) {
  if (!existsFile(p) && !existsDir(p)) return;
  const err = Ref();
  if (!fm.removeItemAtPathError(p, err)) {
    throw new Error("Failed to remove " + p + ": " + ObjC.unwrap(err[0].localizedDescription));
  }
}

function filesEqual(a, b) {
  if (!existsFile(a) || !existsFile(b)) return false;
  const da = $.NSData.dataWithContentsOfFile(a);
  const db = $.NSData.dataWithContentsOfFile(b);
  if (!da || da.isNil() || !db || db.isNil()) return false;
  return Boolean(da.isEqualToData(db));
}

function runProcess(launchPath, args) {
  const task = $.NSTask.alloc.init;
  task.launchPath = launchPath;
  task.arguments = $(args);
  const outPipe = $.NSPipe.pipe;
  const errPipe = $.NSPipe.pipe;
  task.standardOutput = outPipe;
  task.standardError = errPipe;
  task.launch;
  task.waitUntilExit;
  const outData = outPipe.fileHandleForReading.readDataToEndOfFile;
  const outStr = ObjC.unwrap($.NSString.alloc.initWithDataEncoding(outData, $.NSUTF8StringEncoding)) || "";
  return { status: task.terminationStatus, stdout: outStr };
}

function parseIni(path) {
  const sections = {};
  const order = [];
  let current = null;
  const lines = readUtf8(path).split(/\r?\n/);
  for (const raw of lines) {
    const line = raw.trim();
    if (!line || line.startsWith(";") || line.startsWith("#")) continue;
    const secMatch = line.match(/^\[(.+)\]$/);
    if (secMatch) {
      current = secMatch[1].trim();
      if (!(current in sections)) {
        sections[current] = {};
        order.push(current);
      }
      continue;
    }
    const kv = line.match(/^([^=]+)=(.*)$/);
    if (current !== null && kv) {
      sections[current][kv[1].trim()] = kv[2].trim();
    }
  }
  return { sections, order };
}

function resolveZenProfile(explicitPath) {
  if (explicitPath) {
    const resolved = expandPath(explicitPath);
    if (!existsDir(resolved)) {
      throw new Error("Profile directory not found: " + resolved);
    }
    return resolved;
  }

  const zenDir = expandPath("~/Library/Application Support/zen");
  const profilesIni = joinPath(zenDir, "profiles.ini");
  if (!existsFile(profilesIni)) {
    throw new Error(
      "Could not find Zen Browser profiles at '" +
        profilesIni +
        "'. Launch Zen Browser once first, or pass --profile \"/path/to/profile\"."
    );
  }

  const { sections, order } = parseIni(profilesIni);

  // 1. Check [Install*] Default entries first (matches Zen's active install default).
  const installDefaults = [];
  for (const name of order) {
    if (name.startsWith("Install") && sections[name].Default) {
      const candidate = expandPath(joinPath(zenDir, sections[name].Default));
      if (existsDir(candidate) && installDefaults.indexOf(candidate) === -1) {
        installDefaults.push(candidate);
      }
    }
  }
  if (installDefaults.length === 1) {
    return installDefaults[0];
  }

  // 2. Fallback to [Profile*] entries.
  const profiles = [];
  for (const name of order) {
    if (name.startsWith("Profile") && sections[name].Path) {
      const isRel = sections[name].IsRelative !== "0";
      const rawPath = sections[name].Path;
      const candidate = expandPath(isRel ? joinPath(zenDir, rawPath) : rawPath);
      if (existsDir(candidate)) {
        profiles.push({
          name: sections[name].Name || basename(candidate),
          path: candidate,
          isDefault: sections[name].Default === "1",
        });
      }
    }
  }

  if (profiles.length === 0) {
    throw new Error("No existing Zen profile directories found in '" + profilesIni + "'. Pass --profile explicitly.");
  }
  if (profiles.length === 1) {
    return profiles[0].path;
  }

  const marked = profiles.filter((p) => p.isDefault);
  if (marked.length === 1) {
    return marked[0].path;
  }

  if (!isInteractive()) {
    const list = profiles.map((p) => "  - " + p.name + ": " + p.path).join("\n");
    throw new Error("Multiple Zen profiles found. Re-run with --profile:\n" + list);
  }

  println("");
  println("Multiple Zen profiles found:");
  for (let i = 0; i < profiles.length; i++) {
    println("  [" + (i + 1) + "] " + profiles[i].name + "  (" + profiles[i].path + ")");
  }
  while (true) {
    const reply = promptLine("Select profile number (1-" + profiles.length + "): ").trim();
    const idx = parseInt(reply, 10);
    if (!isNaN(idx) && String(idx) === reply && idx >= 1 && idx <= profiles.length) {
      return profiles[idx - 1].path;
    }
    println("Invalid selection. Try again.");
  }
}

function isZenRunning(targetProfile) {
  const lockFile = joinPath(targetProfile, ".parentlock");
  if (existsFile(lockFile)) {
    const lsof = runProcess("/usr/sbin/lsof", ["-a", "-t", lockFile]);
    if (lsof.stdout.trim().length > 0) return true;
  }
  const pgrep = runProcess("/usr/bin/pgrep", ["-x", "zen"]);
  return pgrep.status === 0 && pgrep.stdout.trim().length > 0;
}

function ensureZenClosed(targetProfile, force) {
  if (force) return;
  while (isZenRunning(targetProfile)) {
    if (!isInteractive()) {
      throw new Error("Zen Browser appears to be running. Quit Zen Browser completely and re-run (or pass --force).");
    }
    println("");
    println("Zen Browser is currently running.");
    println("Quit Zen Browser completely (Cmd+Q) so it does not overwrite zen-themes.json on exit.");
    const reply = promptLine("Press Enter once Zen is closed (or type Q to cancel): ").trim();
    if (/^[qQ]/.test(reply)) {
      throw new Error("Cancelled by user.");
    }
  }
}

function backupIfExists(srcFile, backupDir, backupName) {
  if (!existsFile(srcFile)) return false;
  copyFileOverwrite(srcFile, joinPath(backupDir, backupName));
  return true;
}

function readThemesRegistry(registryPath) {
  if (!existsFile(registryPath)) return {};
  const raw = readUtf8(registryPath).trim();
  if (!raw) return {};
  const parsed = JSON.parse(raw);
  return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
}

function rebuildZenThemesCss(targetProfile, registry) {
  const themesRoot = joinPath(targetProfile, "chrome", "zen-themes");
  const outPath = joinPath(targetProfile, "chrome", "zen-themes.css");
  const timestamp = new Date().toUTCString();

  const parts = [
    "/* Zen Mods - Generated by ZenMods.\n",
    "* FILE GENERATED AT: " + timestamp + "\n",
    "* DO NOT EDIT THIS FILE DIRECTLY!\n",
    "* Your changes will be overwritten.\n",
    "* Instead, go to the preferences and edit the mods there.\n",
    "*/\n",
  ];

  for (const key of Object.keys(registry)) {
    const mod = registry[key];
    if (!mod || typeof mod !== "object") continue;
    if (mod.enabled === false) continue;

    const id = mod.id || key;
    if (!id) continue;
    const cssFile = joinPath(themesRoot, id, "chrome.css");
    if (!existsFile(cssFile)) continue;

    const name = mod.name || id;
    const desc = mod.description || "";
    const author = mod.author || "local";

    parts.push("\n/* Name: " + name + " */\n");
    parts.push("/* Description: " + desc + " */\n");
    parts.push("/* Author: @" + author + " */\n");
    parts.push(readUtf8(cssFile));
  }

  parts.push("\n/* End of Zen Mods */\n");
  writeUtf8(outPath, parts.join(""));
}

function escapeRegex(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function unescapeUserPrefString(raw) {
  let out = "";
  for (let i = 0; i < raw.length; i++) {
    if (raw.charAt(i) === "\\" && i + 1 < raw.length) {
      const next = raw.charAt(i + 1);
      if (next === "\\" || next === '"') {
        out += next;
        i++;
        continue;
      }
      if (next === "n") {
        out += "\n";
        i++;
        continue;
      }
      if (next === "r") {
        out += "\r";
        i++;
        continue;
      }
    }
    out += raw.charAt(i);
  }
  return out;
}

function escapeUserPrefString(value) {
  return String(value)
    .replace(/\\/g, "\\\\")
    .replace(/"/g, '\\"')
    .replace(/\r/g, "\\r")
    .replace(/\n/g, "\\n");
}

function insertDeveloperButton(jsonText) {
  const keyAt = jsonText.indexOf('"nav-bar"');
  if (keyAt < 0) return null;
  const bracket = jsonText.indexOf("[", keyAt + 9);
  if (bracket < 0) return null;
  let depth = 0;
  let inString = false;
  let escaped = false;
  let end = -1;
  for (let i = bracket; i < jsonText.length; i++) {
    const ch = jsonText.charAt(i);
    if (inString) {
      if (escaped) {
        escaped = false;
        continue;
      }
      if (ch === "\\") {
        escaped = true;
        continue;
      }
      if (ch === '"') inString = false;
      continue;
    }
    if (ch === '"') {
      inString = true;
      continue;
    }
    if (ch === "[") depth++;
    else if (ch === "]") {
      depth--;
      if (depth === 0) {
        end = i;
        break;
      }
    }
  }
  if (end < 0) return null;
  let items;
  try {
    items = JSON.parse(jsonText.slice(bracket, end + 1));
  } catch (err) {
    return null;
  }
  if (!Array.isArray(items) || items.indexOf("developer-button") !== -1) return null;
  const at = items.indexOf("unified-extensions-button");
  if (at === -1) items.push("developer-button");
  else items.splice(at, 0, "developer-button");
  return jsonText.slice(0, bracket) + JSON.stringify(items) + jsonText.slice(end + 1);
}

function patchCustomizationText(text) {
  const pattern = /^(\s*user_pref\(\s*"browser\.uiCustomization\.state"\s*,\s*")((?:\\.|[^"\\])*)("\s*\)\s*;)/m;
  const match = pattern.exec(text);
  if (!match) return null;
  const nextJson = insertDeveloperButton(unescapeUserPrefString(match[2]));
  if (nextJson === null) return null;
  return text.slice(0, match.index) + match[1] + escapeUserPrefString(nextJson) + match[3] + text.slice(match.index + match[0].length);
}

function placeDeveloperButton(filePath) {
  if (!existsFile(filePath)) return false;
  const current = readUtf8(filePath);
  const next = patchCustomizationText(current);
  if (next === null || next === current) return false;
  writeUtf8(filePath, next);
  return true;
}

function updateUserJs(userJsPath, removeOnly) {
  const existing = existsFile(userJsPath) ? readUtf8(userJsPath) : "";
  const pattern = new RegExp(
    "\\r?\\n?" + escapeRegex(USER_JS_BEGIN) + "[\\s\\S]*?" + escapeRegex(USER_JS_END) + "\\r?\\n?",
    "g"
  );
  const cleaned = existing.replace(pattern, "\n").replace(/^[\r\n]+|[\r\n]+$/g, "");

  if (removeOnly) {
    if (!cleaned) {
      removePath(userJsPath);
    } else {
      writeUtf8(userJsPath, cleaned + "\n");
    }
    return;
  }

  const next = cleaned ? cleaned + "\n\n" + MANAGED_USER_JS + "\n" : MANAGED_USER_JS + "\n";
  writeUtf8(userJsPath, next);
}

function pad2(n) {
  return (n < 10 ? "0" : "") + n;
}

function makeTimestamp() {
  const d = new Date();
  return (
    d.getFullYear() +
    pad2(d.getMonth() + 1) +
    pad2(d.getDate()) +
    "-" +
    pad2(d.getHours()) +
    pad2(d.getMinutes()) +
    pad2(d.getSeconds())
  );
}

function parseArgs(argv) {
  const opts = {
    sourceDir: null,
    profilePath: null,
    uninstall: false,
    skipUserContent: false,
    force: false,
    help: false,
  };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--source" && i + 1 < argv.length) {
      opts.sourceDir = argv[++i];
    } else if (arg === "--profile" && i + 1 < argv.length) {
      opts.profilePath = argv[++i];
    } else if (arg === "--uninstall") {
      opts.uninstall = true;
    } else if (arg === "--skip-user-content") {
      opts.skipUserContent = true;
    } else if (arg === "--force") {
      opts.force = true;
    } else if (arg === "-h" || arg === "--help") {
      opts.help = true;
    } else {
      throw new Error("Unknown argument: " + arg);
    }
  }
  return opts;
}

function resolveBundleDir(explicitSource) {
  if (explicitSource) {
    const resolved = expandPath(explicitSource);
    if (existsFile(joinPath(resolved, "theme.json"))) return resolved;
    throw new Error("Missing theme.json in source directory: " + resolved);
  }
  const cwd = ObjC.unwrap(fm.currentDirectoryPath);
  if (existsFile(joinPath(cwd, "theme.json"))) return cwd;
  const parent = dirname(cwd);
  if (existsFile(joinPath(parent, "theme.json"))) return parent;
  throw new Error("Could not locate theme.json. Pass --source \"/path/to/bundle\".");
}

function run(argv) {
  try {
    const opts = parseArgs(argv || []);
    if (opts.help) {
      println("Usage: Install-macOS.command [--profile PATH] [--uninstall] [--skip-user-content] [--force]");
      return;
    }

    const bundleDir = resolveBundleDir(opts.sourceDir);
    const themeJsonSource = joinPath(bundleDir, "theme.json");
    const chromeCssSource = joinPath(bundleDir, "chrome.css");
    const prefsJsonSource = joinPath(bundleDir, "preferences.json");
    const userContentSource = joinPath(bundleDir, "userContent.css");

    const themeMeta = JSON.parse(readUtf8(themeJsonSource));
    const modId = themeMeta && themeMeta.id;
    if (!modId) {
      throw new Error('theme.json is missing required "id" field.');
    }

    const targetProfile = resolveZenProfile(opts.profilePath);
    println("Target Zen profile: " + targetProfile);

    ensureZenClosed(targetProfile, opts.force);

    const chromeDir = joinPath(targetProfile, "chrome");
    const modDir = joinPath(chromeDir, "zen-themes", modId);
    const registryPath = joinPath(targetProfile, "zen-themes.json");
    const zenThemesCssPath = joinPath(chromeDir, "zen-themes.css");
    const userContentTarget = joinPath(chromeDir, "userContent.css");
    const userJsTarget = joinPath(targetProfile, "user.js");

    const backupDir = joinPath(chromeDir, ".zen-layout-tweaks-backups", makeTimestamp());
    let backedUp = false;
    backedUp = backupIfExists(joinPath(modDir, "chrome.css"), backupDir, "chrome.css") || backedUp;
    backedUp = backupIfExists(joinPath(modDir, "preferences.json"), backupDir, "preferences.json") || backedUp;
    backedUp = backupIfExists(registryPath, backupDir, "zen-themes.json") || backedUp;
    backedUp = backupIfExists(zenThemesCssPath, backupDir, "zen-themes.css") || backedUp;
    backedUp = backupIfExists(userContentTarget, backupDir, "userContent.css") || backedUp;
    backedUp = backupIfExists(userJsTarget, backupDir, "user.js") || backedUp;

    const registry = readThemesRegistry(registryPath);

    if (opts.uninstall) {
      delete registry[modId];
      writeUtf8(registryPath, JSON.stringify(registry, null, 2) + "\n");
      removePath(modDir);
      rebuildZenThemesCss(targetProfile, registry);
      updateUserJs(userJsTarget, true);

      if (existsFile(userContentTarget) && existsFile(userContentSource)) {
        if (filesEqual(userContentTarget, userContentSource)) {
          removePath(userContentTarget);
          println("Removed chrome/userContent.css (matched bundled file).");
        } else {
          println("Kept chrome/userContent.css because it differs from the bundled version.");
        }
      }

      println("");
      println("Zen Layout Tweaks has been uninstalled.");
      if (backedUp) println("Backup saved to: " + backupDir);
      println("You can now launch Zen Browser.");
      return;
    }

    if (!existsFile(chromeCssSource)) {
      throw new Error("Missing chrome.css in bundle directory: " + bundleDir);
    }

    mkdirp(modDir);
    copyFileOverwrite(chromeCssSource, joinPath(modDir, "chrome.css"));

    let installedModPrefs = false;
    const modPrefsTarget = joinPath(modDir, "preferences.json");
    if (existsFile(prefsJsonSource)) {
      copyFileOverwrite(prefsJsonSource, modPrefsTarget);
      installedModPrefs = true;
    } else {
      removePath(modPrefsTarget);
    }

    let installedUserContent = false;
    if (!opts.skipUserContent && existsFile(userContentSource)) {
      copyFileOverwrite(userContentSource, userContentTarget);
      installedUserContent = true;
    }

    const entry = Object.assign({}, themeMeta, { enabled: true });
    registry[modId] = entry;
    writeUtf8(registryPath, JSON.stringify(registry, null, 2) + "\n");

    rebuildZenThemesCss(targetProfile, registry);
    updateUserJs(userJsTarget, false);

    const prefsJsPath = joinPath(targetProfile, "prefs.js");
    backedUp = backupIfExists(prefsJsPath, backupDir, "prefs.js") || backedUp;
    const placedDevtools = placeDeveloperButton(prefsJsPath) | placeDeveloperButton(userJsTarget);

    println("");
    println("Zen Layout Tweaks installed successfully!");
    println("  Mod folder:     " + modDir);
    println("  Registry:       " + registryPath);
    println("  Combined CSS:   " + zenThemesCssPath);
    if (installedUserContent) println("  New Tab CSS:    " + userContentTarget);
    println("  Preferences:    " + userJsTarget);
    if (placedDevtools) println("  DevTools button: placed on the toolbar");
    if (backedUp) println("  Backup saved:   " + backupDir);

    if (existsFile(prefsJsPath)) {
      const prefsText = readUtf8(prefsJsPath);
      if (/^\s*user_pref\(\s*"zen\.view\.use-single-toolbar"\s*,\s*true\s*\)\s*;/m.test(prefsText)) {
        println("");
        println("Note: Single Toolbar mode is currently enabled in prefs.js.");
        println("user.js will switch this profile to Multiple Toolbars on next launch.");
      }
    }

    println("");
    println("Next steps:");
    println("  1. Launch Zen Browser.");
    println("  2. In Settings -> Look and Feel, make sure Multiple Toolbars layout is selected.");
    if (installedModPrefs) {
      println("  3. Optional: In Settings -> Zen Mods -> Zen Layout Tweaks, toggle the 60px Hover Rail.");
    } else {
      println("  3. Optional: Set zen.layout.tweaks.hover-rail = true in about:config for the 60px Hover Rail.");
    }
  } catch (err) {
    writeErr("Error: " + (err && err.message ? err.message : String(err)) + "\n");
    $.exit(1);
  }
}
