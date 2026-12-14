"""Isolated Zen layout checks. Use the zen-layout entry point."""

import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
THEME = json.loads((HERE / "theme.json").read_text())
THEMES = {"green": [[42, 110, 82], [25, 68, 100]], "plum": [[105, 38, 46], [70, 54, 120]]}
PAGE_COLORS = ("#ff1ef0", "#16fb36")
PREFS = {
    "browser.aboutwelcome.enabled": False,
    "browser.shell.checkDefaultBrowser": False,
    "browser.startup.page": 0,
    "browser.startup.homepage": "about:blank",
    "browser.toolbars.bookmarks.visibility": "always",
    "browser.tabs.inTitlebar": 2,
    "browser.tabs.warnOnClose": False,
    "full-screen-api.macos-native-full-screen": True,
    "full-screen-api.macos-native-mode": True,
    "toolkit.cosmeticAnimations.enabled": True,
    "ui.prefersReducedMotion": 0,
    "zen.theme.content-element-separation": 0,
    "zen.urlbar.behavior": "normal",
    "zen.view.compact.animate-sidebar": True,
    "zen.view.compact.enable-at-startup": False,
    "zen.view.compact.should-enable-at-startup": False,
    "zen.view.compact.hide-tabbar": True,
    "zen.view.compact.hide-toolbar": False,
    "zen.view.compact.show-sidebar-and-toolbar-on-hover": True,
    "zen.view.grey-out-inactive-windows": False,
    "zen.view.use-single-toolbar": False,
    "zen.view.sidebar-expanded": True,
    "zen.view.window.scheme": 0,
    "zen.widget.macos.window-vibrancy": False,
    "zen.welcome-screen.seen": True,
}

PROBE = (HERE / "verify.js").read_text()


class Browser:
    """A small Marionette client. The socket is scoped to the process we launched."""

    def __init__(self, process, profile, port):
        self.process = process
        expires = time.monotonic() + 20
        while True:
            if process.poll() is not None:
                raise RuntimeError("Disposable Zen process exited during startup.")
            try:
                self.socket = socket.create_connection(("127.0.0.1", port), timeout=35)
                break
            except ConnectionRefusedError:
                if time.monotonic() >= expires:
                    raise RuntimeError("Disposable Zen never opened its Marionette socket.") from None
                time.sleep(0.1)
        self.stream = self.socket.makefile("rb")
        self.index = 0
        hello = self.receive()
        if hello.get("marionetteProtocol") != 3:
            raise RuntimeError("Unsupported Marionette protocol.")
        capabilities = self.call("WebDriver:NewSession", {"capabilities": {}})["capabilities"]
        if capabilities.get("moz:processID") != process.pid or Path(capabilities["moz:profile"]) != profile:
            raise RuntimeError("Marionette did not connect to the disposable process.")
        self.version = capabilities["browserVersion"]
        self.context("chrome")

    def close(self):
        self.stream.close()
        self.socket.close()

    def receive(self):
        length = bytearray()
        while (char := self.stream.read(1)) != b":":
            if not char or not char.isdigit() or len(length) >= 8:
                raise RuntimeError("Invalid Marionette packet.")
            length.extend(char)
        return json.loads(self.stream.read(int(length)))

    def call(self, method, params):
        self.index += 1
        data = json.dumps([0, self.index, method, params]).encode()
        self.socket.sendall(str(len(data)).encode() + b":" + data)
        kind, index, error, result = self.receive()
        if kind != 1 or index != self.index:
            raise RuntimeError(f"Unexpected reply to {method}.")
        if error:
            raise RuntimeError(f"{method}: {error['message']}")
        return result

    def context(self, value):
        self.call("Marionette:SetContext", {"value": value})

    def js(self, source):
        return self.call("WebDriver:ExecuteScript", {"script": source, "args": []})["value"]

    def async_js(self, source, *args):
        script = """
const done = arguments[arguments.length - 1];
Promise.resolve((%s)(...Array.from(arguments).slice(0,-1))).then(
  value => done({value}),
  error => done({error: String(error), stack: error.stack})
);
""" % source
        response = self.call("WebDriver:ExecuteAsyncScript", {"script": script, "args": args})["value"]
        if "error" in response:
            raise RuntimeError(f"{response['error']}\n{response['stack']}")
        return response["value"]

    def probe(self, operation, *args):
        return self.async_js(PROBE, operation, *args)

    def pointer_move(self, x, y):
        self.call("WebDriver:PerformActions", {
            "actions": [{
                "type": "pointer",
                "id": "mouse",
                "parameters": {"pointerType": "mouse"},
                "actions": [{"type": "pointerMove", "duration": 0, "x": int(x), "y": int(y)}],
            }]
        })

    def page(self, color):
        html = f'<meta charset="utf-8"><title>Layout checker</title><body style="background:{color}">'
        url = "data:text/html," + quote(html)
        self.async_js("""
async url => {
  const principal = Services.scriptSecurityManager.getSystemPrincipal();
  if (gBrowser.selectedBrowser.currentURI.scheme !== "data") {
    gBrowser.selectedTab = gBrowser.addTrustedTab(url, {skipAnimation: true});
  } else {
    gBrowser.selectedBrowser.loadURI(Services.io.newURI(url), {triggeringPrincipal: principal});
  }
  for (let i = 0; i < 80; i++) {
    if (gBrowser.selectedBrowser.currentURI.spec === url) return;
    await new Promise(resolve => setTimeout(resolve, 50));
  }
  throw Error("Zen did not select the contrasting test page");
}
""", url)


def seed(profile, port, css):
    profile.mkdir()
    (profile / "user.js").write_text("".join(
        f"user_pref({json.dumps(name)}, {json.dumps(value)});\n"
        for name, value in {**PREFS, "marionette.port": port}.items()
    ))
    mod = profile / "chrome" / "zen-themes" / THEME["id"]
    mod.mkdir(parents=True)
    (mod / "chrome.css").write_bytes(css)
    mod_prefs = HERE / "preferences.json"
    if mod_prefs.exists():
        (mod / "preferences.json").write_bytes(mod_prefs.read_bytes())
    content_css = HERE / "userContent.css"
    if content_css.exists():
        (profile / "chrome" / "userContent.css").write_bytes(content_css.read_bytes())
        with (profile / "user.js").open("a") as stream:
            stream.write('user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n')
    (profile / "zen-themes.json").write_text(json.dumps({THEME["id"]: THEME}))


def maximum_delta(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def visible_width(frame):
    left, _, width, _ = frame["sidebar"]
    return max(0, min(left + width, frame["size"][0]) - max(left, 0))


def check_window_buttons(state, label, *, fullscreen=False):
    errors = []
    wb = state.get("windowButtons", [0, 0, 0, 0])
    first_x = state.get("firstNavButtonX", 0)
    if fullscreen:
        if max(wb[2:]) > 0.5:
            errors.append(f"{label} still exposed macOS window buttons in fullscreen ({wb}).")
        if first_x and abs(first_x - 11) > 1:
            errors.append(f"{label} did not reset leading toolbar button inset to 11px in fullscreen (got {first_x}).")
        return errors
    if maximum_delta(wb, [17, 11, 60, 14]) > 1:
        errors.append(f"{label} did not position all three macOS window buttons at [17, 11, 60, 14] (got {wb}).")
    if not state.get("windowButtonsNative"):
        errors.append(f"{label} hid native colored macOS traffic lights or left monochrome dot backgrounds enabled.")
    if abs(first_x - 81) > 1:
        errors.append(f"{label} leading toolbar button overlapped or misaligned from x=81px (got {first_x}).")
    if not state.get("windowButtonHits"):
        errors.append(f"{label} blocked pointer hit-testing on one or more macOS traffic-light buttons.")
    return errors


def check_geometry(samples, bookmarks):
    errors = []
    dock = samples["docked"]
    collapse, show, hide, expand = (samples[key] for key in ("collapse", "show", "hide", "expand"))
    compact = collapse[-1]
    opened = samples["open"]
    bottom = lambda rect: rect[1] + rect[3]
    expected_top = bottom(dock["bookmarks"] if bookmarks else dock["toolbar"])
    if dock["compact"] or not compact["compact"] or expand[-1]["compact"]:
        errors.append("Compact Mode command did not complete in both directions.")
    if not dock.get("customtitlebar"):
        errors.append("Root window lost [customtitlebar] (mDrawsIntoWindowFrame), risking a 32px bottom fullscreen strip on external monitors.")
    if dock.get("outerSize") and maximum_delta(dock["size"], dock["outerSize"]) > 1:
        errors.append("Inner viewport size diverged from outer NSWindow frame.")
    for label, frame in (("Docked", dock), ("Compact", compact), ("Floating open", opened), ("Expanded return", expand[-1])):
        errors.extend(check_window_buttons(frame, label))
    if max(abs(dock["sidebar"][1] - expected_top), abs(opened["sidebar"][1] - expected_top)) > 1:
        errors.append("Docked and floating sidebars must start below the toolbar/bookmarks.")
    if min(dock["toolbar"][2:]) <= 0:
        errors.append("The toolbar is hidden.")
    elif any(maximum_delta(dock["toolbar"], f["toolbar"]) > 1 for f in collapse + show + hide + expand):
        errors.append("Toolbar geometry changed while toggling or hovering the sidebar.")
    if dock["size"][0] >= 960 and "urlbar" in dock:
        for label, frame in (("Docked", dock), ("Compact", compact)):
            center = frame["urlbar"][0] + frame["urlbar"][2] / 2
            if abs(center - frame["size"][0] / 2) > 1:
                errors.append(f"{label} URL bar is not centered in the window.")
            if abs(frame["urlbar"][1] - (frame["toolbar"][1] + 2)) > 1 or abs(frame["urlbar"][3] - 32) > 1:
                errors.append(f"{label} URL bar is not vertically centered in the 36px nav bar.")
    if any(maximum_delta(compact["page"], f["page"]) > 1 for f in show + hide):
        errors.append("Page bounds shifted during sidebar hover.")
    if not any(2 < visible_width(f) < visible_width(opened) - 2 for f in show) or not any(
        2 < visible_width(f) < visible_width(opened) - 2 for f in hide
    ):
        errors.append("No intermediate hover motion was measured.")
    for label, frames in (("show", show), ("hide", hide)):
        sliding_frames = [f for f in frames if 2 < visible_width(f) < visible_width(opened) - 2]
        if any("-moz-element(#zen-browser-background)" not in f["backing"] for f in sliding_frames):
            errors.append(f"Floating sidebar lost its workspace background while sliding ({label}).")
    for name, frames in (("Compact Mode", collapse), ("hover", hide)):
        if visible_width(frames[-1]) > 1.1 or frames[-1]["sliding"] or frames[-1]["animating"]:
            errors.append(f"{name} did not park the sidebar.")
        # Gecko can round to the parked bounds in the last frame of a slide.
        parked = (
            f for f in frames
            if f["compact"] and not f["animating"] and not f["sliding"] and visible_width(f) <= 1.1
        )
        if any(f["opacity"] >= 1 / 255 and f["visibility"] == "visible" for f in parked):
            errors.append(f"{name} painted the sidebar after it parked.")
    if visible_width(opened) < 30 or abs(opened["sidebar"][2] - dock["sidebar"][2]) > 1:
        errors.append("Hover did not reveal the sidebar at the docked width.")
    if maximum_delta(dock["page"], expand[-1]["page"]) > 1:
        errors.append("Docked page bounds did not return after toggling Compact Mode.")
    if not any(f["animating"] for f in collapse) or not any(f["animating"] for f in expand):
        errors.append("Compact Mode animation was not observed in both directions.")
    return errors


def check_right_side(state):
    errors = []
    width = state["size"][0]
    if state["page"][2] < 200 or abs(state["page"][0]) > 1:
        errors.append("Right-sidebar layout collapsed or displaced the page container.")
    if abs(state["sidebar"][0] + state["sidebar"][2] - width) > 1:
        errors.append("Right-sidebar is not flush with the right window edge.")
    if abs(state["page"][0] + state["page"][2] - state["sidebar"][0]) > 1:
        errors.append("Page container does not meet the docked right sidebar.")
    if abs(state["toolbar"][0]) > 1 or abs(state["toolbar"][2] - width) > 1:
        errors.append("Right-sidebar toolbar overflowed or shifted horizontally.")
    if width >= 960 and "urlbar" in state:
        center = state["urlbar"][0] + state["urlbar"][2] / 2
        if abs(center - width / 2) > 1 or abs(state["urlbar"][1] - (state["toolbar"][1] + 2)) > 1:
            errors.append("Right-sidebar URL bar lost window or vertical centering.")
    errors.extend(check_window_buttons(state, "Right-sidebar"))
    return errors


def check_rail_hover(samples, right_side):
    errors = []
    rest = samples["rest"]
    hovered = samples["hovered"]
    settled = samples["settled"]
    expand = samples["expand"]
    collapse = samples["collapse"]
    target_w = samples["expandedWidth"]
    rest_w = rest["sidebar"][2]
    win_w = rest["size"][0]
    if abs(rest_w - 60) > 1 or abs(settled["sidebar"][2] - rest_w) > 1:
        errors.append("Docked icon rail did not hold or restore its 60px resting width.")
    if abs(hovered["sidebar"][2] - target_w) > 1:
        errors.append("Hovered docked icon rail did not expand to normal sidebar width.")
    if right_side:
        if abs(hovered["sidebar"][0] + hovered["sidebar"][2] - win_w) > 1:
            errors.append("Hovered right-side icon rail lost right window edge alignment.")
    elif abs(hovered["sidebar"][0]) > 1:
        errors.append("Hovered left-side icon rail shifted off the left window edge.")
    if any(maximum_delta(rest["page"], f["page"]) > 1 for f in expand + collapse + [hovered, settled]):
        errors.append("Page bounds shifted while hovering the docked icon rail.")
    if any(maximum_delta(rest["toolbar"], f["toolbar"]) > 1 for f in expand + collapse + [hovered, settled]):
        errors.append("Toolbar bounds shifted while hovering the docked icon rail.")
    if not any(rest_w + 4 < f["sidebar"][2] < target_w - 4 for f in expand) or not any(
        rest_w + 4 < f["sidebar"][2] < target_w - 4 for f in collapse
    ):
        errors.append("Docked icon rail hover expansion/collapse did not animate smoothly.")
    side_left = hovered["sidebar"][0]
    if maximum_delta(hovered["sidebar"], samples["bgBox"]) > 1:
        errors.append("Hovered docked icon rail #zen-toolbar-background did not fill 100% of sidebar container.")
    if samples["labelBox"][2] < 80 or abs((samples["iconBox"][0] - side_left) - 22) > 1 or abs((samples["labelBox"][0] - side_left) - 48) > 1:
        errors.append("Hovered docked icon rail did not align tab icon (22px) and label (48px) onto the rail axis.")
    if not right_side and maximum_delta(samples["restIconBox"], samples["iconBox"]) > 1:
        errors.append("Hovered left-side icon rail shifted tab icon horizontally or vertically.")
    if abs(samples["hoveredTabBox"][1] - samples["restTabBox"][1]) > 1 or abs(samples["hoveredTabBox"][3] - samples["restTabBox"][3]) > 1:
        errors.append("Hovered docked icon rail shifted tab vertical position or row height.")
    if (
        maximum_delta(samples["expandedTabBgBox"], samples["hoveredTabBgBox"]) > 1
        or maximum_delta(samples["expandedIconBox"], samples["iconBox"]) > 1
        or maximum_delta(samples["expandedLabelBox"], samples["labelBox"]) > 1
        or maximum_delta(samples["expandedEssentialsBox"], samples["hoveredEssentialsBox"]) > 1
    ):
        errors.append("Hovered docked icon rail geometry diverged from permanent expanded sidebar.")
    return errors


def check_tab_sublabels(states):
    errors = []
    for key in ("normalLoaded", "normalPending"):
        if states[key]["display"] != "none":
            errors.append(f"{key} tab exposed .zen-tab-sublabel (display={states[key]['display']}).")
    if states["pinnedChangedPending"]["opacity"] > 0.001:
        errors.append("Unloaded pinned-changed tab exposed .zen-tab-sublabel at rest.")
    if states["customSublabelPending"]["display"] == "none" or states["customSublabelPending"]["opacity"] < 0.2:
        errors.append("Tab with [zen-show-sublabel] hid its custom sublabel when unloaded.")
    return errors


def check_space_switch(samples):
    errors = []
    for direction, frames in (("to no-Essentials space", samples["toEmpty"]), ("to Essentials space", samples["toEssentials"])):
        base = frames[0]
        if any(maximum_delta(base["page"], f["page"]) > 1 for f in frames):
            errors.append(f"Page bounds shifted while switching {direction}.")
        if any(maximum_delta(base["toolbar"], f["toolbar"]) > 1 for f in frames):
            errors.append(f"Toolbar bounds shifted while switching {direction}.")
        if any(maximum_delta(base["sidebar"], f["sidebar"]) > 1 for f in frames):
            errors.append(f"Sidebar bounds shifted while switching {direction}.")
        if any(maximum_delta(base["tabsWrapper"], f["tabsWrapper"]) > 1 for f in frames):
            errors.append(f"#zen-tabs-wrapper shifted while switching {direction}.")
        if any(abs(base["t1Y"] - f["t1Y"]) > 1 or abs(base["t2Y"] - f["t2Y"]) > 1 for f in frames):
            errors.append(f"Workspace tab vertical position shifted while switching {direction}.")
    return errors


def check_library(samples, right_side):
    errors = []
    before, opened, closed = samples["before"], samples["opened"], samples["closed"]
    nav_bottom = opened["navbarWrapper"][1] + opened["navbarWrapper"][3]
    lib = opened["library"]
    win_w, win_h = opened["size"]
    if abs(lib[1] - nav_bottom) > 1:
        errors.append(f"Library top ({lib[1]}) does not start cleanly below toolbar wrapper ({nav_bottom}).")
    if abs((lib[1] + lib[3]) - win_h) > 1:
        errors.append("Library bottom does not reach the bottom edge of the window.")
    if right_side:
        if abs((lib[0] + lib[2]) - win_w) > 1:
            errors.append("Right-side Library is not flush with the right window edge.")
    elif abs(lib[0]) > 1:
        errors.append("Left-side Library is not flush with the left window edge.")
    for key, label in (("toolbar", "Toolbar"), ("navbarWrapper", "Navbar wrapper"), ("urlbar", "URL bar"), ("page", "Page")):
        if maximum_delta(before[key], opened[key]) > 1 or maximum_delta(before[key], closed[key]) > 1:
            errors.append(f"{label} bounds shifted when opening or closing Zen Library.")
    if opened["header"][3] > 0.5 or max(opened.get("cloneButtons", [0, 0, 0, 0])[2:]) > 0.5:
        errors.append("Zen Library header or clone exposed duplicate window-button bounds below the toolbar.")
    for label, frame in (("Library before", before), ("Library open", opened), ("Library closed", closed)):
        errors.extend(check_window_buttons(frame, label))
    if any(pixel[3] < 254 for pixel in opened["chromePixels"]):
        errors.append("Zen Library background is translucent over the page.")
    fh = opened.get("footerHover")
    if not fh or len(fh["boxes"]) < 3:
        errors.append("Zen Library footer buttons were not found.")
    else:
        for b in fh["boxes"]:
            if abs(b[2] - 30) > 0.5 or abs(b[3] - 30) > 0.5:
                errors.append(f"Zen Library footer button is not 30x30 ({b[2]}x{b[3]}).")
                break
        if fh["buttonRadius"] != "6px":
            errors.append(f"Zen Library footer button radius ({fh['buttonRadius']}) does not match 6px squared toolbar style.")
        if fh["buttonBg"] in ("rgba(0, 0, 0, 0)", "transparent"):
            errors.append("Zen Library footer button has no hover background.")
        if fh["iconBg"] not in ("rgba(0, 0, 0, 0)", "transparent"):
            errors.append(f"Zen Library footer icon leaked inner hover background ({fh['iconBg']}).")
        if fh["iconShadow"] != "none" or fh["iconOutline"] != "none":
            errors.append("Zen Library footer icon leaked inner shadow or outline on hover.")
        if fh["checkedButtonBg"] in ("rgba(0, 0, 0, 0)", "transparent") or fh["checkedIconBg"] not in ("rgba(0, 0, 0, 0)", "transparent"):
            errors.append("Zen Library customize button [checked] state did not render a single clean button background.")
    return errors


def check_renames(samples, hover_rail):
    errors = []
    rest = samples["rest"]
    hovered = samples["hovered"]
    tab_r = samples["tabRename"]
    after_tab = samples["afterTabRename"]
    folder_r = samples["folderRename"]
    after_folder = samples["afterFolderRename"]
    space_r = samples["spaceRename"]
    if hover_rail:
        if abs(rest["sidebar"][2] - 60) > 1 or abs(after_tab["sidebarSettled"][2] - 60) > 1 or abs(after_folder["sidebarSettled"][2] - 60) > 1:
            errors.append("Hover-rail mode did not rest or settle back to 60px width.")
        if abs(samples.get("trafficHoverSidebarWidth", 0) - 60) > 1 or abs(samples.get("trafficHoverEssentialsWidth", 0) - 48) > 1:
            errors.append("Hovering the top-left macOS traffic lights unexpectedly expanded or un-collapsed the 60px hover rail.")
        if abs(samples.get("trafficLeaveSidebarWidth", 0) - 60) > 1:
            errors.append("Leaving the top-left macOS traffic lights unexpectedly expanded the 60px hover rail while [zen-has-hover] lingered.")
        if hovered["sidebar"][2] < 180 or tab_r["sidebarWhileRenaming"][2] < 180 or folder_r["sidebarWhileRenaming"][2] < 180:
            errors.append("Hover-rail mode collapsed while hovering or actively renaming a tab/folder.")
        if maximum_delta(rest["page"], hovered["page"]) > 1 or maximum_delta(rest["toolbar"], hovered["toolbar"]) > 1:
            errors.append("Hover-rail mode shifted page or toolbar bounds on hover.")
        if maximum_delta(samples["restIcon"], samples["hoveredIcon"]) > 1:
            errors.append("Hover-rail mode shifted tab icon between 60px rest and hovered states.")
        if abs(samples["restEssentials"][2] - 48) > 1:
            errors.append("Hover-rail mode did not render the 48px collapsed Essentials capsule at rest.")
    errors.extend(check_window_buttons(rest, "Rest"))
    errors.extend(check_window_buttons(hovered, "Hovered"))
    if max(samples.get("domFullscreenButtons", [0, 0, 0, 0])[2:]) > 0.5:
        errors.append("DOM fullscreen [inDOMFullscreen] did not hide macOS window buttons.")
    if samples.get("domFullscreenWarningDisplay") != "none" or max(samples.get("domFullscreenWarningBox", [0, 0, 0, 0])[2:]) > 0.5:
        errors.append(
            f"DOM fullscreen #fullscreen-warning banner remained visible "
            f"(display={samples.get('domFullscreenWarningDisplay')!r}, box={samples.get('domFullscreenWarningBox')})."
        )
    if tab_r["menuHidden"]:
        errors.append("Tab context menu hid 'Edit Title' (context_zen-edit-tab-title).")
    if not tab_r["renamingAttr"] or not tab_r["activeIsInput"] or tab_r["inputBox"][2] < 80 or abs(tab_r["inputBox"][3] - 24) > 1:
        errors.append(f"Tab rename did not focus a visible 24px #tab-label-input (box={tab_r['inputBox']}).")
    if tab_r["origLabelDisplay"] != "none" or tab_r["closeBtnDisplay"] != "none":
        errors.append("Tab rename left original label or close button visible.")
    if tab_r["inputBorderWidth"] < 0.5 or tab_r["inputBg"] in ("rgba(0, 0, 0, 0)", "transparent"):
        errors.append("Tab rename #tab-label-input lacked visible input border/background.")
    if abs(tab_r["inputTextX"] - tab_r["beforeLabelX"]) > 1:
        errors.append(f"Tab rename shifted label text horizontally ({tab_r['beforeLabelX']} -> {tab_r['inputTextX']}).")
    if after_tab["label"] != "Renamed Tab":
        errors.append(f"Tab rename did not commit new title (got {after_tab['label']!r}).")
    if not folder_r["renamingAttr"] or not folder_r["activeIsInput"] or folder_r["inputBox"][2] < 80 or abs(folder_r["inputBox"][3] - 24) > 1:
        errors.append(f"Folder rename did not focus a visible 24px #tab-label-input (box={folder_r['inputBox']}).")
    if folder_r["origLabelDisplay"] != "none":
        errors.append("Folder rename left static .tab-group-label visible.")
    if folder_r["inputBox"][0] < folder_r["folderIconBox"][0] + folder_r["folderIconBox"][2] - 1:
        errors.append("Folder rename #tab-label-input overlapped .tab-group-folder-icon.")
    if abs(folder_r["inputTextX"] - folder_r["beforeFolderLabelX"]) > 1:
        errors.append(f"Folder rename shifted folder text horizontally ({folder_r['beforeFolderLabelX']} -> {folder_r['inputTextX']}).")
    if after_folder["name"] != "Renamed Folder":
        errors.append(f"Folder rename did not commit new folder name (got {after_folder['name']!r}).")
    if space_r["restDisplay"] != "none" or space_r["editingDisplay"] != "flex" or space_r["afterDisplay"] != "none":
        errors.append(f"Workspace rename row visibility failed ({space_r}).")
    if not space_r["activeIsInput"] or space_r["inputBox"][2] < 80:
        errors.append("Workspace rename did not focus a visible #tab-label-input.")
    return errors


def compare_pixels(a, b):
    return max(maximum_delta(x[:3], y[:3]) for x, y in zip(a, b))


def check_paint(docked, floating, contrasting):
    errors = []
    if compare_pixels(docked["toolbarPixels"], floating["toolbarPixels"]) > 3:
        errors.append("Toolbar color changed when the floating sidebar opened.")
    if compare_pixels(docked["sidebarPixels"], floating["sidebarPixels"]) > 12:
        errors.append("Floating sidebar color differs from the docked workspace paint.")
    if compare_pixels(floating["sidebarPixels"], contrasting["sidebarPixels"]) > 3:
        errors.append("Changing the page color changed the floating sidebar pixels.")
    if maximum_delta(floating["pagePixel"][:3], contrasting["pagePixel"][:3]) < 80:
        errors.append("Pixel capture did not see the contrasting page backgrounds.")
    if any(pixel[3] < 254 for pixel in floating["sidebarChromePixels"]):
        errors.append("Floating sidebar chrome is translucent over the page.")
    return errors


def check_hide_toolbar(samples):
    errors = []
    before, collapsed = samples["before"], samples["collapsed"]
    focused, after_blur, restored = samples["urlbarFocused"], samples["afterBlur"], samples["restored"]
    if collapsed["wrapper"][3] > 1:
        errors.append(f"Collapsed navbar wrapper height should be 0px, got {collapsed['wrapper'][3]:.1f}px.")
    if collapsed["bookmarksDisplay"] != "none" and collapsed["bookmarks"][3] > 1:
        errors.append(f"Bookmarks bar stayed visible when toolbar collapsed ({collapsed['bookmarks'][3]:.1f}px).")
    if collapsed["windowButtonsDisplay"] != "none" and collapsed["windowButtons"][2] > 1:
        errors.append("macOS window buttons stayed visible while toolbar was collapsed.")
    if collapsed["page"][1] > 1 or collapsed["sidebar"][1] > 1:
        errors.append(
            f"Page ({collapsed['page'][1]:.1f}px) and sidebar ({collapsed['sidebar'][1]:.1f}px) should start at y = 0 when collapsed."
        )
    if abs(collapsed["page"][3] - collapsed["windowHeight"]) > 1:
        errors.append(
            f"Page should reclaim full window height ({collapsed['windowHeight']}px), got {collapsed['page'][3]:.1f}px."
        )
    if collapsed["toolbarVar"] != "0px":
        errors.append(f"--zen-toolbar-height-with-bookmarks should be 0px when collapsed, got {collapsed['toolbarVar']!r}.")
    if not focused["urlbarFocused"]:
        errors.append("Focusing the URL bar (Cmd+L) failed while the toolbar was collapsed.")
    if focused["urlbar"][3] < 28 or float(focused["urlbarOpacity"] or 0) < 0.9:
        errors.append(
            f"Focused URL bar was not visible while collapsed (h={focused['urlbar'][3]:.1f}px, opacity={focused['urlbarOpacity']})."
        )
    if maximum_delta(focused["page"], collapsed["page"]) > 1:
        errors.append("Focusing the URL bar while collapsed shifted the page bounds.")
    if after_blur["wrapper"][3] > 1:
        errors.append(f"Navbar wrapper did not re-collapse after URL bar blur ({after_blur['wrapper'][3]:.1f}px).")
    if samples.get("shortcut"):
        sc = samples["shortcut"]
        if sc["afterFirstToggle"] is not False or sc["afterSecondToggle"] is not True:
            errors.append(f"Cmd+B AutoConfig toggle did not flip zen.layout.tweaks.hide-toolbar cleanly ({sc}).")
    if maximum_delta(restored["page"], before["page"]) > 1 or maximum_delta(restored["toolbar"], before["toolbar"]) > 1:
        errors.append("Restoring zen.layout.tweaks.hide-toolbar = false did not restore page/toolbar bounds.")
    return errors


def check_hover_rail_pointer(browser):
    errors = []
    samples = {}
    browser.async_js("""
async () => {
  const side = document.getElementById("navigator-toolbox");
  gZenCompactModeManager._setElementExpandAttribute(side, false);
  side.removeAttribute("zen-user-show");
  if (gZenCompactModeManager.preference) gZenCompactModeManager.toggle(true);
  Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
  Services.prefs.setBoolPref("zen.layout.tweaks.hover-rail", true);
  await new Promise(r => setTimeout(r, 350));
}
""")
    try:
        browser.pointer_move(500, 300)
        time.sleep(0.25)
        for label, x, y in (("red", 23, 18), ("yellow", 43, 18), ("green", 63, 18)):
            browser.pointer_move(x, y)
            time.sleep(0.25)
            width = browser.js("return document.getElementById('navigator-toolbox').getBoundingClientRect().width;")
            samples[label] = width
            if abs(width - 60) > 1:
                errors.append(f"Hovering the {label} macOS window button expanded the icon rail to {width:.1f}px.")
        browser.pointer_move(85, 18)
        leave_widths = browser.async_js("""
async () => {
  const side = document.getElementById("navigator-toolbox");
  const widths = [];
  const t0 = performance.now();
  while (performance.now() - t0 < 260) {
    widths.push(side.getBoundingClientRect().width);
    await new Promise(r => setTimeout(r, 25));
  }
  return widths;
}
""")
        samples["leaveMaxWidth"] = max(leave_widths)
        if max(leave_widths) > 61:
            errors.append(f"Leaving the macOS window buttons expanded the icon rail to {max(leave_widths):.1f}px.")
        browser.pointer_move(30, 120)
        time.sleep(0.3)
        rail_width = browser.js("return document.getElementById('navigator-toolbox').getBoundingClientRect().width;")
        samples["railHover"] = rail_width
        if rail_width < 180:
            errors.append(f"Hovering the 60px icon rail did not expand the sidebar ({rail_width:.1f}px).")
        browser.pointer_move(500, 300)
        time.sleep(0.3)
        settled_width = browser.js("return document.getElementById('navigator-toolbox').getBoundingClientRect().width;")
        samples["settled"] = settled_width
        if abs(settled_width - 60) > 1:
            errors.append(f"Leaving the hover rail did not collapse back to 60px ({settled_width:.1f}px).")
    finally:
        browser.pointer_move(500, 300)
        browser.async_js("""
async () => {
  Services.prefs.setBoolPref("zen.layout.tweaks.hover-rail", false);
  await new Promise(r => setTimeout(r, 150));
}
""")
    return samples, errors


def collect(browser, geometry, *, quick=False, revision=None):
    result = {"version": browser.version, "cases": {}, "errors": []}
    browser.probe("ready", revision)
    browser.page(PAGE_COLORS[0])
    if geometry:
        layouts = ((True, True),) if quick else ((False, False), (False, True), (True, False), (True, True))
        for expanded, visible in layouts:
            name = f"{'expanded sidebar' if expanded else 'icon rail'}, bookmarks {'visible' if visible else 'hidden'}"
            frames = browser.probe("geometry", visible, expanded)
            result["cases"][name] = frames
            result["errors"].extend(f"{name}: {error}" for error in check_geometry(frames, visible))
            print(f"Measured {name}.", flush=True)
        for expanded in ((True,) if quick else (False, True)):
            name = f"right {'expanded sidebar' if expanded else 'icon rail'}"
            state = browser.probe("right-side", expanded)
            result["cases"][name] = state
            result["errors"].extend(f"{name}: {error}" for error in check_right_side(state))
            print(f"Measured {name}.", flush=True)
        for right_side in ((False,) if quick else (False, True)):
            name = f"{'right ' if right_side else ''}docked icon rail hover"
            samples = browser.probe("rail-hover", right_side)
            result["cases"][name] = samples
            result["errors"].extend(f"{name}: {error}" for error in check_rail_hover(samples, right_side))
            print(f"Measured {name}.", flush=True)
        sublabels = browser.probe("tab-sublabels")
        result["cases"]["tab sublabels"] = sublabels
        result["errors"].extend(f"tab sublabels: {error}" for error in check_tab_sublabels(sublabels))
        print("Checked tab sublabels.", flush=True)
        for expanded in ((True,) if quick else (True, False)):
            name = f"{'expanded' if expanded else 'rail'} space switch without essentials"
            switch_samples = browser.probe("space-switch", expanded)
            result["cases"][name] = switch_samples
            result["errors"].extend(f"{name}: {error}" for error in check_space_switch(switch_samples))
            print(f"Measured {name}.", flush=True)
        lib_cases = ((False, False, False),) if quick else ((False, False, False), (True, True, False), (True, False, True))
        for visible, expanded, right_side in lib_cases:
            name = f"{'right ' if right_side else ''}library ({'expanded' if expanded else 'rail'}, bookmarks {'visible' if visible else 'hidden'})"
            lib_samples = browser.probe("library", visible, expanded, right_side)
            result["cases"][name] = lib_samples
            result["errors"].extend(f"{name}: {error}" for error in check_library(lib_samples, right_side))
            print(f"Measured {name}.", flush=True)
        for hover_rail in (False, True):
            name = f"{'hover-rail' if hover_rail else 'expanded'} inline renames"
            rename_samples = browser.probe("renames", hover_rail)
            result["cases"][name] = rename_samples
            result["errors"].extend(f"{name}: {error}" for error in check_renames(rename_samples, hover_rail))
            print(f"Checked {name}.", flush=True)
        pointer_samples, pointer_errors = check_hover_rail_pointer(browser)
        result["cases"]["hover-rail pointer traffic lights"] = pointer_samples
        result["errors"].extend(f"hover-rail pointer traffic lights: {error}" for error in pointer_errors)
        print("Checked hover-rail pointer traffic lights.", flush=True)
        hide_toolbar_samples = browser.probe("hide-toolbar")
        result["cases"]["hide-toolbar collapse"] = hide_toolbar_samples
        result["errors"].extend(f"hide-toolbar collapse: {error}" for error in check_hide_toolbar(hide_toolbar_samples))
        print("Checked hide-toolbar collapse.", flush=True)
    if quick:
        return result
    for theme, colors in THEMES.items():
        gradient = browser.probe("theme", colors)
        if "gradient(" not in gradient:
            raise RuntimeError(f"Zen did not paint the {theme} test gradient.")
        for fullscreen in (False, True):
            name = f"{theme}, {'fullscreen' if fullscreen else 'windowed'}"
            browser.probe("window", fullscreen)
            browser.page(PAGE_COLORS[0])
            docked = browser.probe("paint", "docked", None)
            case = {"docked": docked, "gradient": gradient}
            result["cases"][name] = case
            result["errors"].extend(
                f"{name}: {error}" for error in check_window_buttons(docked, "Docked", fullscreen=fullscreen)
            )
            if geometry:
                floating = browser.probe("paint", "floating", docked["sidebarPoints"])
                browser.page(PAGE_COLORS[1])
                contrasting = browser.probe("paint", "floating", docked["sidebarPoints"])
                case.update(floating=floating, contrast=contrasting)
                result["errors"].extend(
                    f"{name}: {error}" for error in check_window_buttons(floating, "Floating", fullscreen=fullscreen)
                )
                result["errors"].extend(f"{name}: {error}" for error in check_paint(docked, floating, contrasting))
            print(f"Sampled {name}.", flush=True)
    return result


def run_in_profile(zen, css, geometry, *, quick=False, revision=None):
    with tempfile.TemporaryDirectory(prefix="zen-layout-check-") as tmp:
        root = Path(tmp).resolve()
        profile = root / "profile"
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
            seed(profile, port, css)
        with (root / "zen.log").open("w+") as log:
            env = {**os.environ, "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1"}
            process = subprocess.Popen(
                [zen, "-no-remote", "-profile", profile, "-marionette"],
                env=env, stdout=log, stderr=log
            )
            browser = None
            try:
                browser = Browser(process, profile, port)
                return collect(browser, geometry, quick=quick, revision=revision)
            except (OSError, ValueError, RuntimeError):
                log.seek(0)
                print("\n".join(log.read().splitlines()[-8:]))
                raise
            finally:
                if browser:
                    browser.close()
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


def run(zen, source, revision, baseline, report, *, quick=False):
    baseline_css = baseline.read_bytes() if baseline else None
    current = run_in_profile(zen, source, geometry=True, quick=quick, revision=revision)
    output = {"current": current}
    if baseline_css is not None:
        prior = run_in_profile(zen, baseline_css, geometry=False)
        output["baseline"] = prior
        for name, values in prior["cases"].items():
            before = values["docked"]
            after = current["cases"][name]["docked"]
            if maximum_delta(before["toolbar"], after["toolbar"]) > 1:
                current["errors"].append(f"{name}: baseline toolbar geometry differs. Use a same-layout baseline for paint.")
            elif compare_pixels(before["toolbarPixels"], after["toolbarPixels"]) > 3:
                current["errors"].append(f"{name}: toolbar paint changed versus baseline.")
    if report:
        report.write_text(json.dumps(output, indent=2) + "\n")
    errors = current["errors"]
    if errors:
        print("\n".join(f"FAIL {error}" for error in errors))
        return 1
    label = "Quick layout check" if quick else "Layout checks"
    print(f"{label} passed in Zen {current['version']}.")
    return 0
