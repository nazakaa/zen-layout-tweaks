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
    "browser.tabs.warnOnClose": False,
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
    if max(abs(dock["sidebar"][1] - expected_top), abs(opened["sidebar"][1] - expected_top)) > 1:
        errors.append("Docked and floating sidebars must start below the toolbar/bookmarks.")
    if min(dock["toolbar"][2:]) <= 0:
        errors.append("The toolbar is hidden.")
    elif any(maximum_delta(dock["toolbar"], f["toolbar"]) > 1 for f in collapse + show + hide + expand):
        errors.append("Toolbar geometry changed while toggling or hovering the sidebar.")
    if any(maximum_delta(compact["page"], f["page"]) > 1 for f in show + hide):
        errors.append("Page bounds shifted during sidebar hover.")
    if not any(2 < visible_width(f) < visible_width(opened) - 2 for f in show + hide):
        errors.append("No intermediate hover motion was measured.")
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
            if geometry:
                floating = browser.probe("paint", "floating", docked["sidebarPoints"])
                browser.page(PAGE_COLORS[1])
                contrasting = browser.probe("paint", "floating", docked["sidebarPoints"])
                case.update(floating=floating, contrast=contrasting)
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
