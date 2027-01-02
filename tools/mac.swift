// The two apps for macOS, in one program. tools/release.py builds it, and the name of the app says what it does:
//
//   Incognito Setup   the window of the installer. What you see is system/setup.html; this shows it, asks macOS for the rights of an
//                     administrator, and starts system/install-mac.sh, which lies inside the app
//   Incognito         in Applications. It opens the page, and turns Incognito on if it is off
//     Incognito notify <title> <text>    shows a notification (app/notifier.py). A click on it opens the app, and with it the page
//     Incognito Setup look <folder>      for the tests: saves a picture of the first page and says what the window knows. Nothing is installed
import AppKit
import Darwin
import UserNotifications
import WebKit

enum Known {
    static let page = URL(string: "http://localhost:8091/")!
    static let state = "/Library/Application Support/Incognito"
}

func answers() -> Bool {  // does the page run?
    let s = socket(AF_INET, SOCK_STREAM, 0)
    if s < 0 { return false }
    defer { close(s) }
    var to = sockaddr_in()
    to.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
    to.sin_family = sa_family_t(AF_INET)
    to.sin_port = in_port_t(8091).bigEndian
    to.sin_addr.s_addr = inet_addr("127.0.0.1")
    return withUnsafePointer(to: &to) { p in
        p.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(s, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) == 0 }
    }
}

func turnOn() -> Bool {  // system/macos.py looks at this file, and starts the services
    guard let f = FileHandle(forWritingAtPath: Known.state + "/switch/person") else { return false }
    f.truncateFile(atOffset: 0)
    f.write(Data("on\n".utf8))
    f.closeFile()
    return true
}

@MainActor func say(_ title: String, _ text: String) {
    NSApp.activate(ignoringOtherApps: true)
    let a = NSAlert()
    a.messageText = title
    a.informativeText = text
    a.runModal()
}

// ---------- the app in Applications

final class Opener: NSObject, NSApplicationDelegate, UNUserNotificationCenterDelegate {
    private var busy = false

    func applicationWillFinishLaunching(_ n: Notification) {
        UNUserNotificationCenter.current().delegate = self  // before macOS hands over the click that started this app
    }

    func applicationDidFinishLaunching(_ n: Notification) {
        let words = CommandLine.arguments
        if words.count == 4 && words[1] == "notify" { notify(words[2], words[3]) } else { open() }
    }

    func applicationShouldHandleReopen(_ a: NSApplication, hasVisibleWindows: Bool) -> Bool {
        open()
        return false
    }

    func userNotificationCenter(_ c: UNUserNotificationCenter, didReceive r: UNNotificationResponse, withCompletionHandler done: @escaping () -> Void) {
        DispatchQueue.main.async { self.open() }
        done()
    }

    private func open() {
        if busy { return }
        busy = true
        DispatchQueue.global().async {
            var on = answers()
            if !on && turnOn() {
                let until = Date().addingTimeInterval(60)
                while !on && Date() < until {
                    Thread.sleep(forTimeInterval: 0.3)
                    on = answers()
                }
            }
            DispatchQueue.main.async {
                if on { NSWorkspace.shared.open(Known.page) } else {
                    say("Incognito does not start", "Restart the Mac. If that does not help, open “Incognito Setup” in Applications, Utilities, and press Update. Only the person who installed Incognito can turn it on.")
                }
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) { NSApp.terminate(nil) }
            }
        }
    }

    private func notify(_ title: String, _ text: String) {  // ends with 0: shown, 3: you do not want any, 4: macOS does not take them from this app
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert]) { allowed, problem in
            if !allowed { exit(problem == nil ? 3 : 4) }
            let c = UNMutableNotificationContent()
            c.title = title
            c.body = text
            center.add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil)) { problem in
                Thread.sleep(forTimeInterval: 1)
                exit(problem == nil ? 0 : 4)
            }
        }
    }
}

// ---------- the installer

final class Setup: NSObject, NSApplicationDelegate, NSWindowDelegate, WKScriptMessageHandler, WKNavigationDelegate {
    private let parts = Bundle.main.resourceURL!.appendingPathComponent("incognito", isDirectory: true)
    private let work = FileManager.default.temporaryDirectory.appendingPathComponent("incognito-setup-" + UUID().uuidString, isDirectory: true)
    private let log = "/Library/Logs/Incognito-Setup.log"
    private var window: NSWindow!
    private var web: WKWebView!
    private var timer: Timer?
    private var busy = false
    private var chosen: URL?  // the data of a version that was tried before
    private var token = ""
    private var told = 0  // lines of the log that the window knows
    private var since = Date()

    func applicationDidFinishLaunching(_ n: Notification) {
        let how = WKWebViewConfiguration()
        how.userContentController.add(self, name: "setup")
        how.websiteDataStore = WKWebsiteDataStore.nonPersistent()
        let size = NSRect(x: 0, y: 0, width: 660, height: 560)
        web = WKWebView(frame: size, configuration: how)
        web.navigationDelegate = self
        window = NSWindow(contentRect: size, styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "Incognito"
        window.backgroundColor = NSColor(srgbRed: 0x11 / 255.0, green: 0x11 / 255.0, blue: 0x11 / 255.0, alpha: 1)
        window.appearance = NSAppearance(named: .darkAqua)
        window.contentView = web
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        web.loadFileURL(parts.appendingPathComponent("system/setup.html"), allowingReadAccessTo: parts.appendingPathComponent("system", isDirectory: true))
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ a: NSApplication) -> Bool { return true }

    func applicationShouldTerminate(_ a: NSApplication) -> NSApplication.TerminateReply {
        if busy { tell("wait", "") }
        return busy ? .terminateCancel : .terminateNow
    }

    func windowShouldClose(_ w: NSWindow) -> Bool {
        if busy { tell("wait", "") }
        return !busy
    }

    func applicationWillTerminate(_ n: Notification) { try? FileManager.default.removeItem(at: work) }

    // the window only shows its own page
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(a.request.url?.isFileURL == true ? .allow : .cancel)
    }

    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        tell("begin", about())
        let words = CommandLine.arguments
        if words.count == 3 && words[1] == "look" { look(words[2]) }
    }

    private func about() -> [String: Any] {
        let here = FileManager.default.fileExists(atPath:)
        let ready = here("/opt/incognito/ready")
        let old = ProcessInfo.processInfo.operatingSystemVersion.majorVersion < 13
        return ["version": Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "", "there": ready, "half": !ready && here("/opt/incognito"),
                "kept": here(Known.state + "/data"), "busy": !here("/opt/incognito") && answers(), "old": old]
    }

    private func tell(_ what: String, _ with: Any) {  // window.said(what, with) in system/setup.html
        guard let d = try? JSONSerialization.data(withJSONObject: [what, with]), let t = String(data: d, encoding: .utf8) else { return }
        web.evaluateJavaScript("said(...\(t))", completionHandler: nil)
    }

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard let b = m.body as? [String: Any], let what = b["do"] as? String else { return }
        switch what {
        case "again": tell("begin", about())
        case "choose": choose()
        case "install", "uninstall": if !busy { start(what, b) }
        case "copy":
            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(b["text"] as? String ?? "", forType: .string)
        case "open":
            NSWorkspace.shared.open(Known.page)
            NSApp.terminate(nil)
        case "close": window.performClose(nil)
        default: break
        }
    }

    private func choose() {
        let p = NSOpenPanel()
        p.canChooseFiles = false
        p.canChooseDirectories = true
        p.message = "Choose the Incognito folder you used before. It has start.py in it."
        p.prompt = "Choose"
        p.beginSheetModal(for: window) { answer in
            guard answer == .OK, let u = p.url else { return }
            let found = [u, u.appendingPathComponent("data", isDirectory: true)].first { FileManager.default.fileExists(atPath: $0.appendingPathComponent("auth.json").path) }
            self.chosen = found
            self.tell("chosen", found == nil ? "" : u.path)
        }
    }

    private func start(_ what: String, _ b: [String: Any]) {
        let files = FileManager.default, only = [FileAttributeKey.posixPermissions: 0o700]
        var said: [String: Any] = [:]
        do {
            try? files.removeItem(at: work)
            try files.createDirectory(at: work, withIntermediateDirectories: true, attributes: only)
            if what == "uninstall" {
                said["delete"] = b["delete"] as? Bool ?? false
            } else if b["copy"] as? Bool == true, let from = chosen {  // the system may not look into your folders, but you just let this app do it
                let to = work.appendingPathComponent("data", isDirectory: true)
                try files.copyItem(at: from, to: to)
                said["copy"] = to.path
            } else if let p = b["password"] as? String, !p.isEmpty {
                said["password"] = p
            }
            let f = work.appendingPathComponent("answers.json")
            guard files.createFile(atPath: f.path, contents: try JSONSerialization.data(withJSONObject: said), attributes: [.posixPermissions: 0o600]) else { throw CocoaError(.fileWriteUnknown) }
            token = UUID().uuidString
            let words = ["/bin/bash", parts.appendingPathComponent("system/install-mac.sh").path, what, String(getuid()), f.path, token]
            if let why = asRoot(words.map { "'" + $0.replacingOccurrences(of: "'", with: "'\\''") + "'" }.joined(separator: " ") + " >/dev/null 2>&1 &") {
                try? files.removeItem(at: work)
                tell("no", why)
                return
            }
        } catch {
            try? files.removeItem(at: work)
            tell("no", "It did not work: \(error.localizedDescription)")
            return
        }
        busy = true
        told = 0
        since = Date()
        tell("started", what)
        timer = Timer.scheduledTimer(timeInterval: 0.25, target: self, selector: #selector(follow), userInfo: nil, repeats: true)
    }

    // macOS shows its own window for the password of an administrator. This app never sees it. -> what went wrong, "" if you pressed Cancel
    private func asRoot(_ command: String) -> String? {
        let quoted = command.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
        let script = NSAppleScript(source: "do shell script \"\(quoted)\" with prompt \"Incognito sets up or removes its services, and the walls around your details.\" with administrator privileges")
        var problem: NSDictionary?
        script?.executeAndReturnError(&problem)
        guard let p = problem else { return script == nil ? "It did not work: macOS could not be asked." : nil }
        return p[NSAppleScript.errorNumber] as? Int == -128 ? "" : "It did not work: " + (p[NSAppleScript.errorMessage] as? String ?? "macOS said no.")
    }

    @objc private func follow() {
        let text = (try? String(contentsOfFile: log, encoding: .utf8)) ?? ""
        var lines = text.components(separatedBy: "\n")
        if lines.first != "Begun " + token {  // from another time, or not there yet
            if Date().timeIntervalSince(since) > 60 { finish(1, "It did not work: the installer did not start.") }
            return
        }
        lines.removeLast()  // not written to the end yet
        while told < lines.count {
            let x = lines[told]
            told += 1
            if x == "Begun " + token { continue }
            let w = x.components(separatedBy: " ")
            if w.count == 3 && w[0] == "Ended" && w[2] == token {
                finish(Int(w[1]) ?? 1, "")
                return
            }
            tell("line", x)
        }
    }

    private func finish(_ code: Int, _ why: String) {
        timer?.invalidate()
        busy = false
        try? FileManager.default.removeItem(at: work)
        if !why.isEmpty { tell("line", why) }
        tell("ended", code)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func look(_ folder: String) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
            self.web.evaluateJavaScript("document.body.innerText") { text, problem in
                print(self.about(), text as? String ?? "nothing: \(String(describing: problem))")
                self.web.takeSnapshot(with: nil) { image, _ in
                    if let t = image?.tiffRepresentation, let png = NSBitmapImageRep(data: t)?.representation(using: .png, properties: [:]) {
                        try? png.write(to: URL(fileURLWithPath: folder).appendingPathComponent("setup.png"))
                    }
                    exit(problem == nil ? 0 : 1)
                }
            }
        }
    }
}

// ---------- both

@MainActor func menu() -> NSMenu {  // without it, pasting a password and Command-Q do not work
    let bar = NSMenu()
    func add(_ title: String, _ items: [(String, Selector, String)]) {
        let top = NSMenuItem(), m = NSMenu(title: title)
        for (name, what, k) in items { m.addItem(withTitle: name, action: what, keyEquivalent: k) }
        top.submenu = m
        bar.addItem(top)
    }
    add("Incognito", [("Quit", #selector(NSApplication.terminate(_:)), "q")])
    add("Edit", [("Cut", #selector(NSText.cut(_:)), "x"), ("Copy", #selector(NSText.copy(_:)), "c"), ("Paste", #selector(NSText.paste(_:)), "v"), ("Select All", #selector(NSText.selectAll(_:)), "a")])
    return bar
}

@MainActor func begin() {
    let app = NSApplication.shared
    let installs = Bundle.main.bundleIdentifier == "global.muru.incognito.setup"
    let does: NSApplicationDelegate = installs ? Setup() : Opener()
    app.setActivationPolicy(installs ? .regular : .accessory)
    app.mainMenu = menu()
    app.delegate = does
    withExtendedLifetime(does) { app.run() }
}

MainActor.assumeIsolated { begin() }
