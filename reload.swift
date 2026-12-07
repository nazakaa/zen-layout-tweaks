import AppKit
import ApplicationServices
import Carbon.HIToolbox

struct ReloadError: Error, CustomStringConvertible {
    let description: String
    init(_ description: String) { self.description = description }
}

let preference = "zen.mods.updated-value-observer"
let titlebarPreference = "browser.tabs.inTitlebar"
let sidebarExpandedPreference = "zen.view.sidebar-expanded"
let hoverRailPreference = "zen.layout.tweaks.hover-rail"

func allTexts(_ root: AXUIElement) -> [String] {
    var result: [String] = []
    var pending = [root]
    while let element = pending.popLast() {
        if role(element) == kAXStaticTextRole, let text: String = value(element, kAXValueAttribute) {
            result.append(text)
        }
        pending.append(contentsOf: children(element).reversed())
    }
    return result
}

func allButtons(_ root: AXUIElement) -> [AXUIElement] {
    var result: [AXUIElement] = []
    var pending = [root]
    while let element = pending.popLast() {
        if role(element) == kAXButtonRole {
            result.append(element)
        }
        pending.append(contentsOf: children(element).reversed())
    }
    return result
}

func value<T>(_ element: AXUIElement, _ attribute: String) -> T? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, attribute as CFString, &result) == .success else {
        return nil
    }
    return result as? T
}

func children(_ element: AXUIElement) -> [AXUIElement] {
    value(element, kAXChildrenAttribute) ?? []
}

func role(_ element: AXUIElement) -> String? {
    value(element, kAXRoleAttribute)
}

func find(_ root: AXUIElement, skipWebContents: Bool = false,
          matching: (AXUIElement) -> Bool) -> AXUIElement? {
    var pending = [root]
    while let element = pending.popLast() {
        if matching(element) { return element }
        if skipWebContents && role(element) == "AXWebArea" { continue }
        pending.append(contentsOf: children(element).reversed())
    }
    return nil
}

func wait<T>(for message: String, _ probe: () -> T?) throws -> T {
    let deadline = ProcessInfo.processInfo.systemUptime + 5
    repeat {
        if let result = probe() { return result }
        RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.08))
    } while ProcessInfo.processInfo.systemUptime < deadline
    throw ReloadError(message)
}

func key(_ code: Int, pid: pid_t, command: Bool = false, text: String? = nil) throws {
    guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else {
        throw ReloadError("Zen lost focus during the reload. Run the command again.")
    }
    for down in [true, false] {
        guard let event = CGEvent(keyboardEventSource: nil, virtualKey: CGKeyCode(code), keyDown: down) else {
            throw ReloadError("Could not send a keyboard event to Zen.")
        }
        event.flags = command ? .maskCommand : []
        if let text = text {
            let utf16 = Array(text.utf16)
            event.keyboardSetUnicodeString(stringLength: utf16.count, unicodeString: utf16)
        }
        event.postToPid(pid)
    }
}

func focus(_ element: AXUIElement) -> Bool {
    AXUIElementSetAttributeValue(element, kAXFocusedAttribute as CFString, kCFBooleanTrue) == .success
}

func reload(pid: pid_t, resetTitlebar: Bool, enableHoverRail: Bool) throws {
    guard let browser = NSRunningApplication(processIdentifier: pid),
          browser.bundleIdentifier == "app.zen-browser.zen" else {
        throw ReloadError("The target profile is no longer open in Zen.")
    }
    guard AXIsProcessTrusted() else {
        throw ReloadError("Enable Accessibility for the app running zen-layout in System Settings → Privacy & Security, then retry.")
    }

    let previousApp = NSWorkspace.shared.frontmostApplication
    let app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 0.5)
    let url = "about:config?zen-layout=" + UUID().uuidString

    func window() -> AXUIElement? { value(app, kAXFocusedWindowAttribute) }
    func reloadPage() -> AXUIElement? {
        guard let current = window() else { return nil }
        return find(current, skipWebContents: true) {
            role($0) == "AXWebArea" &&
                (value($0, kAXURLAttribute) as URL?)?.absoluteString == url
        }
    }

    defer {
        if reloadPage() != nil, NSWorkspace.shared.frontmostApplication?.processIdentifier == pid {
            try? key(kVK_ANSI_W, pid: pid, command: true)
        }
        if NSWorkspace.shared.frontmostApplication?.processIdentifier == pid,
           let previousApp = previousApp, previousApp.processIdentifier != pid {
            previousApp.activate()
        }
    }
    if !browser.isActive {
        browser.activate()
        AXUIElementSetAttributeValue(app, kAXFrontmostAttribute as CFString, kCFBooleanTrue)
    }
    _ = try wait(for: "Could not focus the target Zen window.") {
        NSWorkspace.shared.frontmostApplication?.processIdentifier == pid ? window() : nil
    }

    try key(kVK_ANSI_T, pid: pid, command: true)
    try key(kVK_ANSI_L, pid: pid, command: true)
    _ = try wait(for: "Zen's address field did not focus.") {
        guard let focused: AXUIElement = value(app, kAXFocusedUIElementAttribute) else {
            return nil as AXUIElement?
        }
        var node: AXUIElement? = focused
        while let element = node {
            if role(element) == "AXWebArea" { return nil }
            if role(element) == kAXComboBoxRole { return focused }
            node = value(element, kAXParentAttribute)
        }
        return nil
    }
    try key(kVK_ANSI_A, pid: pid, command: true)
    try key(kVK_ANSI_A, pid: pid, text: url)
    try key(kVK_Return, pid: pid)
    let page = try wait(for: "The temporary Advanced Preferences tab did not open.") { reloadPage() }
    let search = try wait(for: "Open about:config in this profile and complete its first-use prompt, then retry.") {
        find(page) { role($0) == kAXTextFieldRole }
    }
    guard focus(search) else { throw ReloadError("Could not focus Advanced Preferences search.") }
    func findRow(_ name: String, message: String) throws -> AXUIElement {
        try key(kVK_ANSI_A, pid: pid, command: true)
        try key(kVK_ANSI_A, pid: pid, text: name)
        try key(kVK_Return, pid: pid)
        return try wait(for: message) {
            guard let page = reloadPage(), let label = find(page, matching: { element in
                let parts = children(element)
                return !parts.isEmpty && parts.allSatisfy { role($0) == kAXStaticTextRole } &&
                    parts.compactMap { value($0, kAXValueAttribute) as String? }.joined() == name
            }), let row: AXUIElement = value(label, kAXParentAttribute) else { return nil as AXUIElement? }
            return row
        }
    }

    if resetTitlebar {
        let titlebarRow = try findRow(titlebarPreference, message: "Zen's titlebar preference row was not found.")
        // Integer preference rows expose [Edit] at default (2) and [Edit, Reset] when overridden (e.g. 0).
        let buttons = allButtons(titlebarRow)
        if buttons.count >= 2 {
            _ = AXUIElementPerformAction(buttons[buttons.count - 1], kAXPressAction as CFString)
        }
        guard focus(search) else { throw ReloadError("Could not refocus Advanced Preferences search.") }

        if enableHoverRail {
            let railRow = try findRow(hoverRailPreference, message: "Hover-rail preference row was not found.")
            let railButtons = allButtons(railRow)
            if !allTexts(railRow).contains("true"), let first = railButtons.first {
                // Presses Add (+) for a new Boolean pref (defaults to true) or Toggle when false.
                _ = AXUIElementPerformAction(first, kAXPressAction as CFString)
            }
            guard focus(search) else { throw ReloadError("Could not refocus Advanced Preferences search.") }
        }

        let sidebarRow = try findRow(sidebarExpandedPreference, message: "Zen's sidebar-expanded preference row was not found.")
        // Boolean preference rows expose [Toggle] at default (true) and [Toggle, Reset] when false.
        let sidebarButtons = allButtons(sidebarRow)
        if sidebarButtons.count >= 2 {
            _ = AXUIElementPerformAction(sidebarButtons[sidebarButtons.count - 1], kAXPressAction as CFString)
        }
        guard focus(search) else { throw ReloadError("Could not refocus Advanced Preferences search.") }

    }
    try key(kVK_ANSI_A, pid: pid, command: true)
    try key(kVK_ANSI_A, pid: pid, text: preference)
    try key(kVK_Return, pid: pid)

    let toggle = try wait(for: "Zen's mod reload preference was not found.") {
        guard let page = reloadPage(), let label = find(page, matching: { element in
            let parts = children(element)
            return !parts.isEmpty && parts.allSatisfy { role($0) == kAXStaticTextRole } &&
                parts.compactMap { value($0, kAXValueAttribute) as String? }.joined() == preference
        }), let row: AXUIElement = value(label, kAXParentAttribute) else { return nil as AXUIElement? }
        // The exact Boolean preference row puts its toggle before its reset control.
        return find(row) { role($0) == kAXButtonRole }
    }
    guard AXUIElementPerformAction(toggle, kAXPressAction as CFString) == .success else {
        throw ReloadError("Could not trigger Zen's mod rebuild.")
    }
}

do {
    let args = Array(CommandLine.arguments.dropFirst())
    let resetTitlebar = !args.contains("--rollback")
    let enableHoverRail = args.contains("--enable-hover-rail")
    guard let pidArg = args.first(where: { !$0.hasPrefix("-") }), let pid = pid_t(pidArg) else {
        throw ReloadError("Expected the target Zen process ID.")
    }
    try reload(pid: pid, resetTitlebar: resetTitlebar, enableHoverRail: enableHoverRail)
} catch {
    FileHandle.standardError.write(Data("\(error)\n".utf8))
    exit(1)
}
