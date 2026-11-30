/* Runs only in the disposable browser created by verify.py. */
async (operation, ...args) => {
  const root = document.documentElement;
  const get = id => document.getElementById(id);
  const side = get("navigator-toolbox");
  const title = get("titlebar");
  const page = get("zen-tabbox-wrapper");
  const toolbar = get("nav-bar");
  const bookmarks = get("PersonalToolbar");
  const compact = gZenCompactModeManager;
  const wait = ms => new Promise(resolve => window.setTimeout(resolve, ms));

  const box = element => {
    const r = element.getBoundingClientRect();
    return [r.left, r.top, r.width, r.height];
  };

  const measure = () => ({
    sidebar: box(side),
    page: box(page),
    toolbar: box(toolbar),
    bookmarks: box(bookmarks),
    hover: side.hasAttribute("zen-has-hover"),
    emptyTab: side.hasAttribute("zen-has-empty-tab"),
    opacity: Number(getComputedStyle(title).opacity),
    visibility: getComputedStyle(title).visibility,
    compact: compact.preference,
    animating: root.hasAttribute("zen-compact-animating"),
    sliding: side.getAnimations().some(animation =>
      animation.playState === "running" &&
      ["--zen-compact-sidebar-reveal", "translate"].includes(animation.transitionProperty)
    ),
    backing: getComputedStyle(get("zen-toolbar-background")).backgroundImage,
    fullscreen: window.fullScreen,
    size: [innerWidth, innerHeight],
  });

  async function until(test, message) {
    for (let i = 0; i < 100; i++) {
      if (test()) return;
      await wait(50);
    }
    throw Error(message);
  }

  async function trace(action) {
    const start = performance.now();
    const frames = [{t: 0, ...measure()}];
    action();
    while (performance.now() - start < 450) {
      await new Promise(resolve => window.requestAnimationFrame(resolve));
      frames.push({t: performance.now() - start, ...measure()});
    }
    return frames;
  }

  async function pixels(points, composed = false) {
    const canvas = document.createElementNS("http://www.w3.org/1999/xhtml", "canvas");
    canvas.width = canvas.height = 1;
    const ctx = canvas.getContext("2d", {willReadFrequently: true});
    const output = [];
    for (const [x, y] of points) {
      ctx.clearRect(0, 0, 1, 1);
      if (composed) {
        const rect = new DOMRect(x, y, 1, 1);
        const image = await window.browsingContext.currentWindowGlobal.drawSnapshot(
          rect, 1, "rgb(32, 32, 32)", {drawView: true},
        );
        ctx.drawImage(image, 0, 0);
        image.close();
      } else {
        ctx.drawWindow(window, x, y, 1, 1, "transparent", ctx.DRAWWINDOW_DRAW_VIEW);
      }
      output.push(Array.from(ctx.getImageData(0, 0, 1, 1).data));
    }
    return output;
  }

  const toggle = () => compact.toggle(true);
  const setHover = value => compact._setElementExpandAttribute(side, value);

  if (operation === "ready") {
    await until(
      () => gZenWorkspaces.getActiveWorkspace() && !root.hasAttribute("zen-before-loaded"),
      "Zen did not finish startup"
    );
    await gZenThemePicker.promiseInitialized;
    if (gZenVerticalTabsManager.hidesTabsToolbar || root.hasAttribute("zen-welcome-stage")) {
      throw Error("Zen did not open a regular browser window");
    }
    await wait(250);
    gZenMods.triggerModsUpdate();
    const [revision] = args;
    if (revision) {
      await until(
        () => getComputedStyle(root).getPropertyValue("--zen-layout-tweaks-revision").trim() === revision,
        "Zen did not load the stylesheet under test",
      );
    } else {
      await wait(300);
    }
    return {profile: PathUtils.profileDir, ...measure()};
  }
  if (operation === "theme") {
    const colors = args[0].map((c, i) => ({c, x: i ? 75 : 25, y: i ? 75 : 25, isPrimary: i === 0}));
    const workspace = gZenWorkspaces.getActiveWorkspace();
    gZenThemePicker.onWorkspaceChange(workspace, false, {
      ...workspace.theme, gradientColors: colors, opacity: 0.6, texture: 0,
    });
    return getComputedStyle(get("zen-browser-background")).getPropertyValue("--zen-main-browser-background");
  }
  if (operation === "window") {
    const fullscreen = args[0];
    if (window.fullScreen !== fullscreen) window.fullScreen = fullscreen;
    await until(() => window.fullScreen === fullscreen, "Window did not enter the requested mode");
    await wait(900);
    return measure();
  }
  if (operation === "geometry") {
    const [showBookmarks, expanded] = args;
    Services.prefs.setBoolPref("zen.view.sidebar-expanded", expanded);
    await until(
      () => root.hasAttribute("zen-sidebar-expanded") === expanded,
      "Sidebar did not switch between expanded and icon rail",
    );
    setToolbarVisibility(bookmarks, showBookmarks, false, false);
    setHover(false);
    side.removeAttribute("zen-user-show");
    if (compact.preference) toggle();
    await wait(650);
    const docked = measure();
    const collapse = await trace(toggle);
    const show = await trace(() => setHover(true));
    const open = measure();
    const hide = await trace(() => setHover(false));
    const expand = await trace(toggle);
    return {docked, collapse, show, open, hide, expand};
  }
  if (operation === "paint") {
    const [mode, points] = args;
    if (compact.preference !== (mode === "floating")) {
      setHover(false);
      toggle();
      await wait(600);
    }
    setHover(mode === "floating");
    await wait(650);
    const state = measure();
    const sidebarX = Math.round(state.sidebar[0] + 9);
    const sidebarY = Math.max(state.sidebar[1], state.page[1]);
    const toolbarPoints = [
      [Math.round(state.toolbar[0] + 3), Math.round(state.toolbar[1] + 4)],
      [Math.round(state.toolbar[0] + state.toolbar[2] / 2), Math.round(state.toolbar[1] + 2)],
      [Math.round(state.toolbar[0] + state.toolbar[2] - 4), Math.round(state.toolbar[1] + 4)],
    ];
    const sidebarPoints = points || [0.38, 0.52, 0.66, 0.80].map(portion => [
      sidebarX, Math.round(sidebarY + state.sidebar[3] * portion),
    ]);
    const pagePoint = [Math.round(state.page[0] + state.page[2] / 2), sidebarPoints[1][1]];
    return {
      ...state, sidebarPoints, toolbarPoints,
      toolbarPixels: await pixels(toolbarPoints, true),
      sidebarPixels: await pixels(sidebarPoints, true),
      sidebarChromePixels: await pixels(sidebarPoints),
      pagePixel: (await pixels([pagePoint], true))[0],
    };
  }
  throw Error("Unknown layout check: " + operation);
}
