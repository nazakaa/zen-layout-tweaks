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
    urlbar: box(get("urlbar-container")),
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
    customtitlebar: root.hasAttribute("customtitlebar"),
    windowButtons: (() => {
      const container = gZenVerticalTabsManager.actualWindowButtons;
      const btn = container?.querySelector(".titlebar-buttonbox");
      return btn ? box(btn) : [0, 0, 0, 0];
    })(),
    windowButtonsNative: (() => {
      const container = gZenVerticalTabsManager.actualWindowButtons;
      const btn = container?.querySelector(".titlebar-buttonbox");
      if (!container || !btn) return false;
      return (
        getComputedStyle(container).backgroundImage === "none" &&
        Number(getComputedStyle(btn).opacity) === 1
      );
    })(),
    firstNavButtonX: (() => {
      const el = document.querySelector(
        '#nav-bar-customization-target > :not([hidden], [collapsed="true"], #vertical-spacer, toolbarspring, toolbartabstop, #urlbar-container)',
      );
      return el ? el.getBoundingClientRect().left : 0;
    })(),
    windowButtonHits: (() => {
      const container = gZenVerticalTabsManager.actualWindowButtons;
      if (!container || window.fullScreen || root.hasAttribute("inFullscreen")) return false;
      return [23, 47, 70].every(
        x => document.elementFromPoint(x, 18)?.closest(".titlebar-buttonbox-container") === container,
      );
    })(),
    size: [innerWidth, innerHeight],
    outerSize: [outerWidth, outerHeight],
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
    setHover(false);
    if (compact.preference) {
      compact._preventAnimateCollapse = true;
      toggle();
      await until(
        () => !compact.preference && !root.hasAttribute("zen-compact-animating") && !side.hasAttribute("animate"),
        "Compact Mode did not finish exiting before window mode change",
      );
      await wait(150);
    }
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
  if (operation === "right-side") {
    const [expanded] = args;
    setHover(false);
    side.removeAttribute("zen-user-show");
    if (compact.preference) toggle();
    Services.prefs.setBoolPref("zen.view.sidebar-expanded", expanded);
    Services.prefs.setBoolPref("zen.tabs.vertical.right-side", true);
    try {
      await until(
        () => root.hasAttribute("zen-right-side") && root.hasAttribute("zen-sidebar-expanded") === expanded,
        "Sidebar did not switch to right-side mode",
      );
      await wait(350);
      return measure();
    } finally {
      Services.prefs.setBoolPref("zen.tabs.vertical.right-side", false);
      await until(() => !root.hasAttribute("zen-right-side"), "Sidebar did not return to left-side mode");
      await wait(150);
    }
  }
  if (operation === "rail-hover") {
    const [rightSide] = args;
    setHover(false);
    side.removeAttribute("zen-user-show");
    if (compact.preference) toggle();
    await wait(350);
    if (rightSide) Services.prefs.setBoolPref("zen.tabs.vertical.right-side", true);
    Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
    const addedEssentials = [];
    try {
      await until(
        () => root.hasAttribute("zen-sidebar-expanded") && root.hasAttribute("zen-right-side") === Boolean(rightSide),
        "Sidebar did not enter expanded baseline mode",
      );
      for (let i = 0; i < 4; i++) {
        const t = gBrowser.addTrustedTab("data:text/html,<title>Essential</title>", {skipAnimation: true});
        gZenPinnedTabManager.addToEssentials(t);
        addedEssentials.push(t);
      }
      await wait(300);
      const tab = gBrowser.selectedTab;
      const expandedWidth = box(side)[2];
      const expandedTabBgBox = box(tab.querySelector(".tab-background"));
      const expandedIconBox = box(tab.querySelector(".tab-icon-image"));
      const expandedLabelBox = box(tab.querySelector(".tab-label-container"));
      const expandedEssentialsBox = box(side.querySelector(".zen-essentials-container:not([hidden])"));
      Services.prefs.setBoolPref("zen.view.sidebar-expanded", false);
      await until(
        () => !root.hasAttribute("zen-sidebar-expanded") && root.hasAttribute("zen-right-side") === Boolean(rightSide),
        "Sidebar did not enter docked icon-rail test mode",
      );
      await wait(350);
      const rest = measure();
      const restTabBox = box(tab);
      const restIconBox = box(tab.querySelector(".tab-icon-image"));
      const expand = await trace(() => setHover(true));
      const hovered = measure();
      const bgBox = box(get("zen-toolbar-background"));
      const hoveredTabBox = box(tab);
      const hoveredTabBgBox = box(tab.querySelector(".tab-background"));
      const iconBox = box(tab.querySelector(".tab-icon-image"));
      const labelBox = box(tab.querySelector(".tab-label-container"));
      const hoveredEssentialsBox = box(side.querySelector(".zen-essentials-container:not([hidden])"));
      const collapse = await trace(() => setHover(false));
      const settled = measure();
      return {
        expandedWidth,
        expandedTabBgBox,
        expandedIconBox,
        expandedLabelBox,
        expandedEssentialsBox,
        rest,
        restTabBox,
        restIconBox,
        expand,
        hovered,
        bgBox,
        hoveredTabBox,
        hoveredTabBgBox,
        iconBox,
        labelBox,
        hoveredEssentialsBox,
        collapse,
        settled,
      };
    } finally {
      for (const t of addedEssentials) gBrowser.removeTab(t);
      setHover(false);
      if (rightSide) {
        Services.prefs.setBoolPref("zen.tabs.vertical.right-side", false);
        await until(() => !root.hasAttribute("zen-right-side"), "Sidebar did not return to left-side mode");
      }
      Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
      await until(() => root.hasAttribute("zen-sidebar-expanded"), "Sidebar did not restore expanded mode");
      await wait(150);
    }
  }
  if (operation === "tab-sublabels") {
    Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
    await until(() => root.hasAttribute("zen-sidebar-expanded"), "Sidebar did not enter expanded mode");
    const created = [];
    const sublabelState = tab => {
      const el = tab.querySelector(".zen-tab-sublabel");
      const cs = getComputedStyle(el);
      return {display: cs.display, opacity: Number(cs.opacity)};
    };
    try {
      const normalLoaded = gBrowser.addTrustedTab("data:text/html,<title>Loaded</title>", {skipAnimation: true});
      const normalPending = gBrowser.addTrustedTab("data:text/html,<title>Pending</title>", {
        createLazyBrowser: true,
        skipAnimation: true,
      });
      const pinnedChangedPending = gBrowser.addTrustedTab("data:text/html,<title>Pinned</title>", {
        createLazyBrowser: true,
        skipAnimation: true,
      });
      gBrowser.pinTab(pinnedChangedPending);
      pinnedChangedPending.setAttribute("zen-pinned-changed", "true");
      const customSublabelPending = gBrowser.addTrustedTab("data:text/html,<title>Live Folder Item</title>", {
        createLazyBrowser: true,
        skipAnimation: true,
      });
      customSublabelPending.setAttribute("zen-show-sublabel", "Custom subtitle");
      created.push(normalLoaded, normalPending, pinnedChangedPending, customSublabelPending);
      await wait(100);
      return {
        normalLoaded: sublabelState(normalLoaded),
        normalPending: sublabelState(normalPending),
        pinnedChangedPending: sublabelState(pinnedChangedPending),
        customSublabelPending: sublabelState(customSublabelPending),
      };
    } finally {
      for (const t of created) gBrowser.removeTab(t);
    }
  }
  if (operation === "space-switch") {
    const [expanded] = args;
    setHover(false);
    side.removeAttribute("zen-user-show");
    if (compact.preference) toggle();
    Services.prefs.setBoolPref("zen.workspaces.separate-essentials", true);
    Services.prefs.setBoolPref("zen.view.sidebar-expanded", expanded);
    await until(
      () => root.hasAttribute("zen-sidebar-expanded") === expanded,
      "Sidebar did not enter requested mode for space-switch check",
    );
    await wait(250);
    const ws1 = gZenWorkspaces.getActiveWorkspace();
    const addedTabs = [];
    let ws2 = null;
    try {
      for (let i = 0; i < 4; i++) {
        const t = gBrowser.addTrustedTab("data:text/html,<title>Essential</title>", {skipAnimation: true});
        gZenPinnedTabManager.addToEssentials(t);
        addedTabs.push(t);
      }
      const t1 = gBrowser.addTrustedTab("data:text/html,<title>WS1 Tab</title>", {skipAnimation: true});
      addedTabs.push(t1);
      gBrowser.selectedTab = t1;
      await wait(250);
      ws2 = await gZenWorkspaces.createAndSaveWorkspace("NoEssentialsCheck", undefined, false, 1);
      const t2 = gBrowser.addTrustedTab("data:text/html,<title>WS2 Tab</title>", {
        skipAnimation: true,
        userContextId: 1,
      });
      addedTabs.push(t2);
      gBrowser.selectedTab = t2;
      await wait(300);

      const sampleSwitch = async (fromWs, toWs) => {
        await gZenWorkspaces.changeWorkspace(fromWs);
        await wait(300);
        const snap = () => ({
          sidebar: box(side),
          page: box(page),
          toolbar: box(toolbar),
          tabsWrapper: box(get("zen-tabs-wrapper")),
          t1Y: box(t1)[1],
          t2Y: box(t2)[1],
        });
        const frames = [snap()];
        const switching = gZenWorkspaces.changeWorkspace(toWs);
        let finished = false;
        switching.then(() => {
          finished = true;
        });
        for (let i = 0; i < 45 && !finished; i++) {
          await new Promise(resolve => window.requestAnimationFrame(resolve));
          frames.push(snap());
        }
        await switching;
        await wait(150);
        frames.push(snap());
        return frames;
      };

      const toEmpty = await sampleSwitch(ws1, ws2);
      const toEssentials = await sampleSwitch(ws2, ws1);
      return {toEmpty, toEssentials};
    } finally {
      if (ws2) {
        await gZenWorkspaces.changeWorkspace(ws1);
        await gZenWorkspaces.removeWorkspace(ws2.uuid);
      }
      for (const t of addedTabs) {
        if (t.isConnected && !t.closing) gBrowser.removeTab(t);
      }
      Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
      await until(() => root.hasAttribute("zen-sidebar-expanded"), "Sidebar did not restore expanded mode");
      await wait(150);
    }
  }
  if (operation === "library") {
    const [showBookmarks, expanded, rightSide] = args;
    const ZenLibrary = customElements.get("zen-library");
    const lib = document.querySelector("zen-library");
    const navbarWrapper = get("zen-appcontent-navbar-wrapper");
    setHover(false);
    side.removeAttribute("zen-user-show");
    if (compact.preference) toggle();
    setToolbarVisibility(bookmarks, showBookmarks, false, false);
    Services.prefs.setBoolPref("zen.view.sidebar-expanded", expanded);
    if (rightSide) Services.prefs.setBoolPref("zen.tabs.vertical.right-side", true);
    try {
      await until(
        () => root.hasAttribute("zen-sidebar-expanded") === expanded && root.hasAttribute("zen-right-side") === Boolean(rightSide),
        "Sidebar did not enter requested mode for library check",
      );
      await wait(250);
      const before = {
        ...measure(),
        navbarWrapper: box(navbarWrapper),
      };
      ZenLibrary.toggle("downloads");
      await until(
        () => lib.hasAttribute("open") && !lib.hasAttribute("transitioning"),
        "Zen Library did not finish opening",
      );
      await wait(150);
      const libBox = box(lib);
      const cloneBtns = document.querySelector(".zen-library-window-buttons-clone");
      const header = get("zen-library-header");
      const footerBtns = [...document.querySelectorAll("#zen-library-footer > .toolbarbutton-1")];
      const customizeBtn = get("zen-library-customize-button") || footerBtns[1];
      let footerHover = null;
      if (customizeBtn) {
        const icon = customizeBtn.querySelector(".toolbarbutton-icon");
        const flushTransitions = el => {
          void getComputedStyle(el).backgroundColor;
          for (const anim of el.getAnimations({subtree: true})) {
            anim.finish();
          }
        };
        InspectorUtils.addPseudoClassLock(customizeBtn, ":hover");
        try {
          flushTransitions(customizeBtn);
          const btnStyle = getComputedStyle(customizeBtn);
          const iconStyle = icon ? getComputedStyle(icon) : null;
          footerHover = {
            boxes: footerBtns.map(box),
            buttonBg: btnStyle.backgroundColor,
            buttonRadius: btnStyle.borderTopLeftRadius,
            iconBg: iconStyle ? iconStyle.backgroundColor : "",
            iconShadow: iconStyle ? iconStyle.boxShadow : "",
            iconOutline: iconStyle ? iconStyle.outlineStyle : "",
          };
        } finally {
          InspectorUtils.removePseudoClassLock(customizeBtn, ":hover");
          flushTransitions(customizeBtn);
        }
        customizeBtn.toggleAttribute("checked", true);
        try {
          flushTransitions(customizeBtn);
          const btnStyle = getComputedStyle(customizeBtn);
          const iconStyle = icon ? getComputedStyle(icon) : null;
          footerHover.checkedButtonBg = btnStyle.backgroundColor;
          footerHover.checkedIconBg = iconStyle ? iconStyle.backgroundColor : "";
        } finally {
          customizeBtn.removeAttribute("checked");
          flushTransitions(customizeBtn);
        }
      }
      const samplePoints = [0.35, 0.65].map(p => [
        Math.round(libBox[0] + libBox[2] - 24),
        Math.round(libBox[1] + libBox[3] * p),
      ]);
      const opened = {
        ...measure(),
        navbarWrapper: box(navbarWrapper),
        library: libBox,
        header: header ? box(header) : [0, 0, 0, 0],
        cloneButtons: cloneBtns ? box(cloneBtns) : [0, 0, 0, 0],
        footerHover,
        chromePixels: await pixels(samplePoints),
      };
      ZenLibrary.toggle();
      await until(
        () => !lib.hasAttribute("open") && lib.hidden,
        "Zen Library did not finish closing",
      );
      await wait(150);
      const closed = {
        ...measure(),
        navbarWrapper: box(navbarWrapper),
      };
      return {before, opened, closed};
    } finally {
      if (lib.hasAttribute("open")) {
        ZenLibrary.close();
        await until(() => !lib.hasAttribute("open"), "Zen Library did not close during cleanup");
      }
      if (rightSide) {
        Services.prefs.setBoolPref("zen.tabs.vertical.right-side", false);
        await until(() => !root.hasAttribute("zen-right-side"), "Sidebar did not return to left-side mode");
      }
      setToolbarVisibility(bookmarks, true, false, false);
      Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
      await until(() => root.hasAttribute("zen-sidebar-expanded"), "Sidebar did not restore expanded mode");
      await wait(150);
    }
  }
  if (operation === "paint") {
    const [mode, points] = args;
    const wantFloating = mode === "floating";
    if (compact.preference !== wantFloating) {
      setHover(false);
      compact._preventAnimateCollapse = true;
      toggle();
      await until(
        () => compact.preference === wantFloating && !root.hasAttribute("zen-compact-animating") && !side.hasAttribute("animate"),
        "Compact Mode did not finish toggling for paint sampling",
      );
      await wait(200);
    }
    if (window.fullScreen) {
      side.style.setProperty("transition", "none", "important");
    }
    setHover(wantFloating);
    await wait(window.fullScreen ? 250 : 650);
    if (window.fullScreen) {
      side.style.removeProperty("transition");
    }
    await until(
      () => (!window.fullScreen ? !measure().sliding : true) && (!wantFloating || box(side)[0] >= -1),
      "Floating sidebar did not finish opening for paint sampling",
    );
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
  if (operation === "renames") {
    const [hoverRail] = args;
    setHover(false);
    side.removeAttribute("zen-user-show");
    if (compact.preference) toggle();
    Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
    Services.prefs.setBoolPref("zen.layout.tweaks.hover-rail", Boolean(hoverRail));
    const addedTabs = [];
    let folder = null;
    try {
      await until(() => root.hasAttribute("zen-sidebar-expanded"), "Sidebar did not enter expanded mode");
      for (let i = 0; i < 4; i++) {
        const et = gBrowser.addTrustedTab("data:text/html,<title>Essential</title>", {skipAnimation: true});
        gZenPinnedTabManager.addToEssentials(et);
        addedTabs.push(et);
      }
      const tab = gBrowser.addTrustedTab("data:text/html,<title>Original Tab</title>", {skipAnimation: true});
      addedTabs.push(tab);
      gBrowser.selectedTab = tab;
      await wait(350);

      const rest = measure();
      const restIcon = box(tab.querySelector(".tab-icon-image"));
      const restEssentials = box(side.querySelector(".zen-essentials-container:not([hidden])"));
      const setRailHover = value => {
        if (value) {
          InspectorUtils.addPseudoClassLock(side, ":hover");
        } else {
          InspectorUtils.removePseudoClassLock(side, ":hover");
        }
      };
      let trafficHoverSidebarWidth = rest.sidebar[2];
      let trafficHoverEssentialsWidth = restEssentials[2];
      let trafficLeaveSidebarWidth = rest.sidebar[2];
      if (hoverRail) {
        const winContainer = gZenVerticalTabsManager.actualWindowButtons;
        InspectorUtils.addPseudoClassLock(winContainer, ":hover");
        if (winContainer.parentElement) InspectorUtils.addPseudoClassLock(winContainer.parentElement, ":hover");
        InspectorUtils.addPseudoClassLock(side, ":hover");
        setHover(true);
        try {
          await wait(220);
          trafficHoverSidebarWidth = box(side)[2];
          trafficHoverEssentialsWidth = box(side.querySelector(".zen-essentials-container:not([hidden])"))[2];
          // Simulate leaving the traffic-light buttons while Zen's 150ms keepHoverDuration still holds [zen-has-hover].
          InspectorUtils.removePseudoClassLock(side, ":hover");
          if (winContainer.parentElement) InspectorUtils.removePseudoClassLock(winContainer.parentElement, ":hover");
          InspectorUtils.removePseudoClassLock(winContainer, ":hover");
          await wait(220);
          trafficLeaveSidebarWidth = box(side)[2];
        } finally {
          InspectorUtils.removePseudoClassLock(side, ":hover");
          if (winContainer.parentElement) InspectorUtils.removePseudoClassLock(winContainer.parentElement, ":hover");
          InspectorUtils.removePseudoClassLock(winContainer, ":hover");
          setHover(false);
          await wait(220);
        }
      }
      root.setAttribute("inDOMFullscreen", "true");
      let domFullscreenButtons = [0, 0, 0, 0];
      let domFullscreenWarningBox = [0, 0, 0, 0];
      let domFullscreenWarningDisplay = null;
      const fsWarning = get("fullscreen-warning");
      try {
        const btn = gZenVerticalTabsManager.actualWindowButtons?.querySelector(".titlebar-buttonbox");
        domFullscreenButtons = btn ? box(btn) : [0, 0, 0, 0];
        if (fsWarning) {
          fsWarning.removeAttribute("hidden");
          try {
            fsWarning.showPopover?.();
          } catch (e) {}
          fsWarning.setAttribute("onscreen", "");
          domFullscreenWarningBox = box(fsWarning);
          domFullscreenWarningDisplay = getComputedStyle(fsWarning).display;
        }
      } finally {
        if (fsWarning) {
          fsWarning.removeAttribute("onscreen");
          try {
            fsWarning.hidePopover?.();
          } catch (e) {}
          fsWarning.setAttribute("hidden", "");
        }
        root.removeAttribute("inDOMFullscreen");
      }
      if (hoverRail) {
        setRailHover(true);
        await wait(350);
      }
      const hovered = measure();
      const hoveredIcon = box(tab.querySelector(".tab-icon-image"));
      const beforeLabelX = box(tab.querySelector(".tab-label"))[0];

      TabContextMenu.contextTab = tab;
      gZenPinnedTabManager.updatePinnedTabContextMenu(tab);
      const tabMenuHidden = Boolean(get("context_zen-edit-tab-title")?.hidden);

      const labelContainer = tab.querySelector(".tab-label-container");
      labelContainer.dispatchEvent(new MouseEvent("dblclick", {bubbles: true, cancelable: true, view: window}));
      await wait(120);
      if (hoverRail) {
        setRailHover(false);
        await wait(260);
      }
      const tabInput = get("tab-label-input");
      const tabInputCs = tabInput ? getComputedStyle(tabInput) : null;
      const tabRename = {
        menuHidden: tabMenuHidden,
        renamingAttr: root.getAttribute("zen-renaming-tab") === "true",
        activeIsInput: document.activeElement === tabInput,
        sidebarWhileRenaming: box(side),
        origLabelDisplay: getComputedStyle(labelContainer).display,
        closeBtnDisplay: getComputedStyle(tab.querySelector(".tab-close-button")).display,
        inputBox: tabInput ? box(tabInput) : [0, 0, 0, 0],
        beforeLabelX,
        inputTextX: tabInput
          ? box(tabInput)[0] + parseFloat(tabInputCs.borderLeftWidth) + parseFloat(tabInputCs.paddingLeft)
          : 0,
        inputBg: tabInputCs ? tabInputCs.backgroundColor : "",
        inputBorderWidth: tabInputCs ? parseFloat(tabInputCs.borderTopWidth) : 0,
      };
      if (tabInput) {
        tabInput.value = "Renamed Tab";
        tabInput.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true}));
        await wait(260);
      }
      const afterTabRename = {
        label: tab.label,
        sidebarSettled: box(side),
      };

      if (hoverRail) {
        setRailHover(true);
        await wait(300);
      }
      const ftab = gBrowser.addTrustedTab("data:text/html,<title>Folder Child</title>", {skipAnimation: true});
      addedTabs.push(ftab);
      folder = gZenFolders.createFolder([ftab], {renameFolder: false, label: "Original Folder"});
      await wait(180);
      const beforeFolderLabelX = box(folder.labelElement)[0] + parseFloat(getComputedStyle(folder.labelElement).paddingInlineStart);
      folder.rename();
      await wait(120);
      if (hoverRail) {
        setRailHover(false);
        await wait(260);
      }
      const folderInput = get("tab-label-input");
      const folderInputCs = folderInput ? getComputedStyle(folderInput) : null;
      const folderRename = {
        renamingAttr: root.getAttribute("zen-renaming-tab") === "true",
        activeIsInput: document.activeElement === folderInput,
        sidebarWhileRenaming: box(side),
        origLabelDisplay: getComputedStyle(folder.labelElement).display,
        folderIconBox: box(folder.icon),
        inputBox: folderInput ? box(folderInput) : [0, 0, 0, 0],
        beforeFolderLabelX,
        inputTextX: folderInput
          ? box(folderInput)[0] + parseFloat(folderInputCs.borderLeftWidth) + parseFloat(folderInputCs.paddingLeft)
          : 0,
      };
      if (folderInput) {
        folderInput.value = "Renamed Folder";
        folderInput.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", bubbles: true}));
        await wait(260);
      }
      const afterFolderRename = {
        name: folder.name,
        sidebarSettled: box(side),
      };

      const wsIndicator = gZenWorkspaces.activeWorkspaceIndicator;
      const wsRestDisplay = getComputedStyle(wsIndicator).display;
      if (hoverRail) {
        setRailHover(true);
        await wait(300);
      }
      gZenTabRenamer.start({
        target: wsIndicator.querySelector(".zen-current-workspace-indicator-name"),
      });
      await wait(120);
      const wsInput = get("tab-label-input");
      const spaceRename = {
        restDisplay: wsRestDisplay,
        editingDisplay: getComputedStyle(wsIndicator).display,
        activeIsInput: document.activeElement === wsInput,
        inputBox: wsInput ? box(wsInput) : [0, 0, 0, 0],
      };
      if (wsInput) {
        wsInput.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}));
        await wait(120);
      }
      spaceRename.afterDisplay = getComputedStyle(wsIndicator).display;

      return {
        rest,
        restIcon,
        restEssentials,
        trafficHoverSidebarWidth,
        trafficHoverEssentialsWidth,
        trafficLeaveSidebarWidth,
        domFullscreenButtons,
        domFullscreenWarningBox,
        domFullscreenWarningDisplay,
        hovered,
        hoveredIcon,
        tabRename,
        afterTabRename,
        folderRename,
        afterFolderRename,
        spaceRename,
      };
    } finally {
      InspectorUtils.removePseudoClassLock(side, ":hover");
      get("tab-label-input")?.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape", bubbles: true}));
      await wait(80);
      if (folder?.isConnected) folder.delete();
      for (const t of addedTabs) {
        if (t.isConnected && !t.closing) gBrowser.removeTab(t);
      }
      setHover(false);
      Services.prefs.setBoolPref("zen.layout.tweaks.hover-rail", false);
      Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
      await until(() => root.hasAttribute("zen-sidebar-expanded"), "Sidebar did not restore expanded mode");
      await wait(150);
    }
  }
  if (operation === "hide-toolbar") {
    const wrapper = get("zen-appcontent-navbar-wrapper");
    const bookmarksEl = get("PersonalToolbar");
    const urlbarEl = get("urlbar");
    const measureCollapsed = () => {
      const btnBox = document.querySelector(".titlebar-buttonbox-container:not(.zen-library-window-buttons-clone)");
      return {
        wrapper: box(wrapper),
        bookmarks: box(bookmarksEl),
        bookmarksDisplay: bookmarksEl ? getComputedStyle(bookmarksEl).display : null,
        windowButtons: box(btnBox),
        windowButtonsDisplay: btnBox ? getComputedStyle(btnBox).display : null,
        page: box(page),
        sidebar: box(side),
        windowHeight: window.innerHeight,
        toolbarVar: getComputedStyle(root).getPropertyValue("--zen-toolbar-height-with-bookmarks").trim(),
        urlbar: box(urlbarEl),
        urlbarOpacity: urlbarEl ? getComputedStyle(urlbarEl).opacity : null,
        urlbarFocused: Boolean(gURLBar?.focused),
        pref: Services.prefs.getBoolPref("zen.layout.tweaks.hide-toolbar", false),
      };
    };
    setHover(false);
    side.removeAttribute("zen-user-show");
    if (compact.preference) compact.toggle(true);
    Services.prefs.setBoolPref("zen.view.sidebar-expanded", true);
    Services.prefs.setBoolPref("zen.layout.tweaks.hover-rail", false);
    Services.prefs.setBoolPref("zen.layout.tweaks.hide-toolbar", false);
    Services.prefs.setCharPref("browser.toolbars.bookmarks.visibility", "always");
    await wait(200);
    const before = measure();
    try {
      Services.prefs.setBoolPref("zen.layout.tweaks.hide-toolbar", true);
      await wait(180);
      const collapsed = measureCollapsed();

      gURLBar.focus();
      await wait(180);
      const urlbarFocused = measureCollapsed();

      gURLBar.blur();
      await wait(180);
      const afterBlur = measureCollapsed();

      let shortcut = null;
      if (get("zen-mouse-gestures-keyset")) {
        const keyEl =
          get("zen-layout-toggle-toolbar") ||
          get("viewBookmarksSidebarKb");
        if (keyEl) {
          keyEl.dispatchEvent(new CustomEvent("command", {bubbles: true}));
          await wait(120);
          const afterFirstToggle = Services.prefs.getBoolPref("zen.layout.tweaks.hide-toolbar", false);
          keyEl.dispatchEvent(new CustomEvent("command", {bubbles: true}));
          await wait(120);
          const afterSecondToggle = Services.prefs.getBoolPref("zen.layout.tweaks.hide-toolbar", false);
          shortcut = {keyId: keyEl.id, afterFirstToggle, afterSecondToggle};
        }
      }

      Services.prefs.setBoolPref("zen.layout.tweaks.hide-toolbar", false);
      await wait(180);
      const restored = measure();
      return {before, collapsed, urlbarFocused, afterBlur, shortcut, restored};
    } finally {
      gURLBar?.blur();
      Services.prefs.setBoolPref("zen.layout.tweaks.hide-toolbar", false);
      await wait(120);
    }
  }
  throw Error("Unknown layout check: " + operation);
}
