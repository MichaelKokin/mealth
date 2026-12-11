// MEALTH as a Mac app: the local dashboard in its own window, with the green heart in the Dock.
//
// Built on the person's own Mac by `python3 -m mealth app build` (swiftc from the Command Line Tools, no Xcode
// project). It is a window around the same page the browser shows. On launch it asks the project's own Python
// (`python3 -m mealth app start`) for the page: that attaches to a MEALTH server already running (the background
// service, or `serve` in a Terminal) or starts one. On quit it stops only a server it started itself; the background
// services (the regular sync, the Apple import) are separate launchd jobs and keep running.
//
// Contents/Resources/mealth-app.json, written by the build: {"project", "python", "labels"} and, with
// `build --url`, "url": then the app opens that local page as it is and starts nothing.
// The window's size and place are kept by AppKit (setFrameAutosaveName) in this app's own preferences.
//
// Hidden modes for the build: --selftest, and --iconset <rendered.png> <folder.iconset>.
import AppKit
import WebKit

struct Launch: Decodable {
    let url: String?
    let pid: Int32?
    let labels: [String: String]?
    let error: String?
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var page: URL?
    var startedPid: Int32?
    var labels: [String: String] = [:]

    func say(_ key: String, _ fallback: String) -> String { labels[key] ?? fallback }

    func applicationDidFinishLaunching(_ note: Notification) {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()  // nothing of the page is kept outside the project
        web = WKWebView(frame: .zero, configuration: configuration)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 860),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "MEALTH"
        window.minSize = NSSize(width: 720, height: 520)
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("MEALTH main window")  // remembers the size and place between launches
        window.makeKeyAndOrderFront(nil)
        buildMenu()
        showMessage("MEALTH", "…")
        NSApp.activate(ignoringOtherApps: true)
        DispatchQueue.global(qos: .userInitiated).async {
            let launch = Self.start()
            DispatchQueue.main.async { self.opened(launch) }
        }
    }

    static func settings() -> [String: Any] {
        guard let url = Bundle.main.url(forResource: "mealth-app", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return [:] }
        return object
    }

    // Runs `python3 -m mealth app start` in the project folder; it prints one JSON line and exits.
    static func start() -> Launch {
        let settings = settings()
        let builtLabels = settings["labels"] as? [String: String]
        if let fixed = settings["url"] as? String {  // build --url: a fixed local page, nothing to start
            return Launch(url: fixed, pid: nil, labels: builtLabels, error: nil)
        }
        guard let project = settings["project"] as? String, let python = settings["python"] as? String else {
            return Launch(url: nil, pid: nil, labels: nil, error: "This app has no project folder. Build it again: python3 -m mealth app build --yes")
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: python)
        process.arguments = ["-m", "mealth", "app", "start"]
        process.currentDirectoryURL = URL(fileURLWithPath: project)
        var env = ProcessInfo.processInfo.environment
        env["MEALTH_HOME"] = project
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        process.environment = env
        let output = Pipe()
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        do { try process.run() } catch {
            return Launch(url: nil, pid: nil, labels: nil, error: "Could not run \(python): \(error.localizedDescription)")
        }
        let data = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        if let launch = try? JSONDecoder().decode(Launch.self, from: data) { return launch }
        return Launch(url: nil, pid: nil, labels: builtLabels,
                      error: "MEALTH did not answer (exit \(process.terminationStatus)). In Terminal, in \(project): python3 -m mealth app start")
    }

    func opened(_ launch: Launch) {
        labels = launch.labels ?? [:]
        buildMenu()
        startedPid = launch.pid
        if let text = launch.url, let url = URL(string: text) {
            page = url
            web.load(URLRequest(url: url))
        } else {
            showMessage(say("errorTitle", "MEALTH could not start"), launch.error ?? "")
        }
    }

    func showMessage(_ title: String, _ text: String) {
        func escape(_ s: String) -> String {
            s.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
        }
        web.loadHTMLString("""
            <html><body style="font:15px -apple-system;padding:48px;color:#1b2f7a;background:#eef3ff">
            <h2 style="font-weight:500">\(escape(title))</h2><p style="max-width:640px;line-height:1.5">\(escape(text))</p>
            </body></html>
            """, baseURL: nil)
    }

    // The page itself stays in the window; vendor pages and other sites open in the person's browser.
    static func isPage(_ url: URL?) -> Bool {
        guard let url = url else { return false }
        if url.scheme == "about" || url.scheme == "data" { return true }
        return url.scheme == "http" && (url.host == "127.0.0.1" || url.host == "localhost")
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if Self.isPage(action.request.url) || action.request.url == nil {
            decisionHandler(.allow)
        } else {
            NSWorkspace.shared.open(action.request.url!)
            decisionHandler(.cancel)
        }
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url {
            if Self.isPage(url) { webView.load(action.request) } else { NSWorkspace.shared.open(url) }
        }
        return nil
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { failed(error) }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        failed(error)
    }

    func failed(_ error: Error) {
        if (error as NSError).code == NSURLErrorCancelled { return }
        showMessage(say("errorTitle", "MEALTH could not start"), error.localizedDescription)
    }

    @objc func reload(_ sender: Any?) {
        if let page = page, web.url == nil || !Self.isPage(web.url) || web.url?.scheme == "about" {
            web.load(URLRequest(url: page))
        } else {
            web.reload()
        }
    }

    @objc func openInBrowser(_ sender: Any?) {
        if let url = web.url, Self.isPage(url), url.scheme == "http" { NSWorkspace.shared.open(url) }
        else if let page = page { NSWorkspace.shared.open(page) }
    }

    @objc func about(_ sender: Any?) {
        NSApp.orderFrontStandardAboutPanel(options: [
            .credits: NSAttributedString(string: say("aboutText", "Your health data, on this Mac only.")),
        ])
    }

    func buildMenu() {
        let main = NSMenu()
        func item(_ title: String, _ action: Selector?, _ key: String, _ mods: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let entry = NSMenuItem(title: title, action: action, keyEquivalent: key)
            entry.keyEquivalentModifierMask = mods
            return entry
        }
        func submenu(_ title: String, _ items: [NSMenuItem]) -> NSMenu {
            let menu = NSMenu(title: title)
            items.forEach { menu.addItem($0) }
            let holder = NSMenuItem()
            holder.submenu = menu
            main.addItem(holder)
            return menu
        }
        _ = submenu("MEALTH", [
            item(say("about", "About MEALTH"), #selector(about(_:)), ""),
            .separator(),
            item(say("hide", "Hide MEALTH"), #selector(NSApplication.hide(_:)), "h"),
            item(say("hideOthers", "Hide Others"), #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            item(say("showAll", "Show All"), #selector(NSApplication.unhideAllApplications(_:)), ""),
            .separator(),
            item(say("quit", "Quit MEALTH"), #selector(NSApplication.terminate(_:)), "q"),
        ])
        // Edit: without it, ⌘C and ⌘V do not reach the page's fields.
        _ = submenu(say("edit", "Edit"), [
            item(say("undo", "Undo"), Selector(("undo:")), "z"),
            item(say("redo", "Redo"), Selector(("redo:")), "z", [.command, .shift]),
            .separator(),
            item(say("cut", "Cut"), #selector(NSText.cut(_:)), "x"),
            item(say("copy", "Copy"), #selector(NSText.copy(_:)), "c"),
            item(say("paste", "Paste"), #selector(NSText.paste(_:)), "v"),
            item(say("selectAll", "Select All"), #selector(NSText.selectAll(_:)), "a"),
        ])
        _ = submenu(say("view", "View"), [
            item(say("reload", "Reload"), #selector(reload(_:)), "r"),
            item(say("openInBrowser", "Open in Browser"), #selector(openInBrowser(_:)), "o", [.command, .shift]),
        ])
        let windowMenu = submenu(say("window", "Window"), [
            item(say("minimize", "Minimize"), #selector(NSWindow.performMiniaturize(_:)), "m"),
            item(say("zoom", "Zoom"), #selector(NSWindow.performZoom(_:)), ""),
            item(say("close", "Close"), #selector(NSWindow.performClose(_:)), "w"),
        ])
        NSApp.mainMenu = main
        NSApp.windowsMenu = windowMenu
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ note: Notification) {
        if let pid = startedPid, pid > 1 { kill(pid, SIGTERM) }  // only the server this app started
    }
}

// The rendered icon has a white square behind the rounded body: make it transparent, keeping the soft shadow.
func makeIconset(_ source: String, _ folder: String) -> Bool {
    guard let data = try? Data(contentsOf: URL(fileURLWithPath: source)),
          let input = NSBitmapImageRep(data: data), input.pixelsWide == input.pixelsHigh else { return false }
    let size = input.pixelsWide
    guard let canvas = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8,
                                        samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                        bytesPerRow: 0, bitsPerPixel: 0) else { return false }
    let scale = Double(size) / 1024, low = 100 * scale, high = 924 * scale, radius = 185 * scale
    let shadow = (r: 0x1b / 255.0, g: 0x2f / 255.0, b: 0x7a / 255.0)
    for y in 0..<size {
        for x in 0..<size {
            let color = input.colorAt(x: x, y: y)?.usingColorSpace(.deviceRGB) ?? .white
            let (px, py) = (Double(x) + 0.5, Double(y) + 0.5)
            let dx = max(low + radius - px, 0, px - (high - radius)), dy = max(low + radius - py, 0, py - (high - radius))
            let outside = (dx * dx + dy * dy).squareRoot() - radius  // > 0 outside the rounded body
            var r = Double(color.redComponent), g = Double(color.greenComponent), b = Double(color.blueComponent), a = 1.0
            if outside > -1 {
                let darkness = max((1 - r) / (1 - shadow.r), (1 - g) / (1 - shadow.g), (1 - b) / (1 - shadow.b))
                let shade = min(max(darkness, 0), 1)
                let cover = min(max(0.5 - outside, 0), 1)  // anti-aliased edge of the body
                a = cover + (1 - cover) * shade
                if cover < 1 && a > 0 {  // un-blend from white
                    r = min(max((r - (1 - a)) / a, 0), 1); g = min(max((g - (1 - a)) / a, 0), 1)
                    b = min(max((b - (1 - a)) / a, 0), 1)
                }
            }
            canvas.setColor(NSColor(deviceRed: r, green: g, blue: b, alpha: a), atX: x, y: y)
        }
    }
    try? FileManager.default.createDirectory(atPath: folder, withIntermediateDirectories: true)
    let full = NSImage(size: NSSize(width: size, height: size))
    full.addRepresentation(canvas)
    for side in [16, 32, 128, 256, 512] {
        for factor in [1, 2] {
            let pixels = side * factor
            guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels, bitsPerSample: 8,
                                             samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                             bytesPerRow: 0, bitsPerPixel: 0) else { return false }
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
            NSGraphicsContext.current?.imageInterpolation = .high
            full.draw(in: NSRect(x: 0, y: 0, width: pixels, height: pixels))
            NSGraphicsContext.restoreGraphicsState()
            let name = factor == 1 ? "icon_\(side)x\(side).png" : "icon_\(side)x\(side)@2x.png"
            guard let png = rep.representation(using: .png, properties: [:]),
                  (try? png.write(to: URL(fileURLWithPath: folder).appendingPathComponent(name))) != nil else { return false }
        }
    }
    return true
}

let arguments = CommandLine.arguments
if arguments.count > 1 && arguments[1] == "--selftest" {
    let ok = AppDelegate.isPage(URL(string: "http://127.0.0.1:8780/#agent")) && AppDelegate.isPage(URL(string: "http://localhost:8780/"))
        && !AppDelegate.isPage(URL(string: "https://cloud.ouraring.com/")) && !AppDelegate.isPage(URL(string: "http://example.com/"))
        && !AppDelegate.isPage(URL(string: "file:///etc/hosts"))
    print(ok ? "selftest ok" : "selftest failed")
    exit(ok ? 0 : 1)
}
if arguments.count > 3 && arguments[1] == "--iconset" {
    exit(makeIconset(arguments[2], arguments[3]) ? 0 : 1)
}
let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
