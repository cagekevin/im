// =====================================================================
// 美股复盘系统 — 常驻菜单栏工具 (原生 Swift)
// ---------------------------------------------------------------------
// 形态：菜单栏常驻 + Dock 图标（regular）——顶部菜单栏出图标，底部 Dock 也在。
// 单实例：flock 文件锁（内核保证原子互斥，崩溃自动释放）。
// 启动时若服务未运行会自动拉起；已在运行则只标记健康状态。
//
// 菜单：
//   服务：启动 / 停止 / 重启 / 状态自检
//   打开：观察台 / 账本 / 快照索引
//   数据：生成今日快照 / 抓数据 / 执行扫描
//   日志与目录：查看运行日志 / 打开状态目录 / 在访达中显示项目
//   其它：退出
//
// 经验来源：workbuddy2api-panel/packaging/mac/menubar/main.swift（1004 行）
// 照搬的机制：flock 单实例、端口探测、四重进程清理、信号处理器、
//              performShutdown 幂等、showInfo/notify 分工、PATH_ENV、
//              SF Symbol 矢量图标、applicationShouldHandleReopen。
// =====================================================================
import Cocoa
import Foundation
import UserNotifications

// MARK: - 配置

let HOME = NSHomeDirectory()

// 项目根定位：从 .app 自身位置向上找含 AGENTS.md + l2-compute 的目录。
func looksLikeProject(_ dir: String) -> Bool {
  let fm = FileManager.default
  return fm.fileExists(atPath: (dir as NSString).appendingPathComponent("AGENTS.md"))
      && fm.fileExists(atPath: (dir as NSString).appendingPathComponent("l2-compute"))
      && fm.fileExists(atPath: (dir as NSString).appendingPathComponent("l3-analysis"))
}

func resolveProjectDir() -> String {
  var probe = (Bundle.main.bundlePath as NSString).deletingLastPathComponent
  for _ in 0..<6 {
    if looksLikeProject(probe) { return probe }
    let parent = (probe as NSString).deletingLastPathComponent
    if parent == probe { break }
    probe = parent
  }
  let candidates = [
    (HOME as NSString).appendingPathComponent("Documents/Project/im"),
    (HOME as NSString).appendingPathComponent("Project/im"),
  ]
  for c in candidates where looksLikeProject(c) { return c }
  return candidates[0]
}

let PROJECT_DIR = resolveProjectDir()
let PORT = 8765
let PANEL_URL = "http://127.0.0.1:\(PORT)/"
let LEDGER_URL = "http://127.0.0.1:\(PORT)/?view=ledger"
let SNAPSHOT_INDEX_URL = "http://127.0.0.1:\(PORT)/snapshots/index.html"
let APP_NAME = "复盘终端"

// 服务脚本（pyenv Python 3.12 —— 系统 Python 没有 fastapi）
let PYTHON_BIN = (HOME as NSString).appendingPathComponent(".pyenv/versions/3.12.13/bin/python3")
let SERVER_SCRIPT = (PROJECT_DIR as NSString).appendingPathComponent("l3-analysis/trading_system/server/app.py")
// 定时任务的安装/卸载脚本（launchd 每分钟敲 tick.py --trigger scheduler）。
let LAUNCHD_SCRIPT = (PROJECT_DIR as NSString).appendingPathComponent("packaging/mac/launchd/install.sh")
let STATE_DIR = (PROJECT_DIR as NSString).appendingPathComponent("l3-analysis/trading_system/state")
let LOG_FILE = (STATE_DIR as NSString).appendingPathComponent("server.log")
let PID_FILE = (STATE_DIR as NSString).appendingPathComponent("server.pid")
let LOCK_PATH = "/tmp/im_review_menubar.lock"

// MARK: - 路径环境（Finder 双击启动时 PATH 极简，必须内置）

func buildPathEnv() -> String {
  var dirs: [String] = []
  dirs.append((HOME as NSString).appendingPathComponent(".pyenv/versions/3.12.13/bin"))
  dirs.append((HOME as NSString).appendingPathComponent(".local/bin"))
  dirs.append(contentsOf: [
    "/opt/homebrew/bin", "/opt/homebrew/sbin",
    "/usr/local/bin", "/usr/local/sbin",
    "/usr/bin", "/bin", "/usr/sbin", "/sbin",
  ])
  return dirs.joined(separator: ":")
}

let PATH_ENV = buildPathEnv()

// MARK: - 进程工具

func runCommand(_ cmd: String, args: [String], cwd: String?, outFile: String? = nil, errFile: String? = nil, extraEnv: [String: String] = [:], input: String? = nil) -> (Int32, String) {
  let p = Process()
  p.executableURL = URL(fileURLWithPath: cmd)
  p.arguments = args
  if let c = cwd { p.currentDirectoryPath = c }
  var env = ["PATH": PATH_ENV, "HOME": HOME, "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"]
  for (k, v) in extraEnv { env[k] = v }
  p.environment = env

  let pipe = Pipe()
  if let o = outFile, let fh = fileHandleForLog(o) {
    p.standardOutput = fh
    if let e = errFile, let fh2 = fileHandleForLog(e) { p.standardError = fh2 } else { p.standardError = fh }
  } else {
    p.standardOutput = pipe
    p.standardError = pipe
  }
  if let i = input {
    let inPipe = Pipe()
    p.standardInput = inPipe
    try? p.run()
    inPipe.fileHandleForWriting.write(i.data(using: .utf8)!)
    inPipe.fileHandleForWriting.closeFile()
  } else {
    try? p.run()
  }
  var output = ""
  if outFile == nil {
    let d = pipe.fileHandleForReading.readDataToEndOfFile()
    output = String(data: d, encoding: .utf8) ?? ""
  }
  p.waitUntilExit()
  return (p.terminationStatus, output)
}

func fileHandleForLog(_ path: String) -> FileHandle? {
  let dir = (path as NSString).deletingLastPathComponent
  if !FileManager.default.fileExists(atPath: dir) {
    try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
  }
  if !FileManager.default.fileExists(atPath: path) {
    FileManager.default.createFile(atPath: path, contents: nil)
  }
  guard let fh = FileHandle(forWritingAtPath: path) else { return nil }
  fh.seekToEndOfFile()
  return fh
}

func portAlive() -> Bool {
  let (code, out) = runCommand("/usr/sbin/lsof", args: ["-tiTCP:\(PORT)", "-sTCP:LISTEN"], cwd: nil)
  return code == 0 && !out.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
}

// 递归结束进程树（先叶子后根），避免留下孤儿占端口。
func killProcessTree(rootPid: Int32) {
  var descendants: [Int32] = []
  var frontier: [Int32] = [rootPid]
  var depth: [Int32: Int] = [rootPid: 0]
  while !frontier.isEmpty {
    let current = frontier
    frontier = []
    let pidsArg = current.map(String.init).joined(separator: ",")
    let (_, out) = runCommand("/usr/bin/pgrep", args: ["-P", pidsArg], cwd: nil)
    var children: [Int32] = []
    for line in out.split(separator: "\n") {
      if let c = Int32(String(line)), c != rootPid { children.append(c) }
    }
    for c in children { depth[c] = (depth[current.first ?? rootPid] ?? 0) + 1 }
    descendants.append(contentsOf: children)
    frontier = children
  }
  for pid in descendants.sorted(by: { (depth[$0] ?? 0) > (depth[$1] ?? 0) }) {
    kill(pid, SIGKILL)
  }
  kill(rootPid, SIGKILL)
}

func killPort() {
  let (_, out) = runCommand("/usr/sbin/lsof", args: ["-tiTCP:\(PORT)", "-sTCP:LISTEN"], cwd: nil)
  for line in out.split(separator: "\n") {
    if let pid = Int32(String(line)) { killProcessTree(rootPid: pid) }
  }
}

// 按脚本路径清理：覆盖「已启动但还没监听端口」的窗口期。
// pgrep -f 是子串匹配，用 ps 复核命令行，确认是本项目的 app.py 才杀。
func killByProjectScript() {
  let (_, out) = runCommand("/usr/bin/pgrep", args: ["-f", SERVER_SCRIPT], cwd: nil)
  for line in out.split(separator: "\n") {
    guard let pid = Int32(String(line)) else { continue }
    let (_, cmdOut) = runCommand("/bin/ps", args: ["-o", "command=", "-p", String(pid)], cwd: nil)
    if cmdOut.trimmingCharacters(in: .whitespacesAndNewlines).contains(SERVER_SCRIPT) {
      killProcessTree(rootPid: pid)
    }
  }
}

func projectScriptAlive() -> Bool {
  let (_, out) = runCommand("/usr/bin/pgrep", args: ["-f", SERVER_SCRIPT], cwd: nil)
  for line in out.split(separator: "\n") {
    guard let pid = Int32(String(line)) else { continue }
    let (_, cmdOut) = runCommand("/bin/ps", args: ["-o", "command=", "-p", String(pid)], cwd: nil)
    if cmdOut.trimmingCharacters(in: .whitespacesAndNewlines).contains(SERVER_SCRIPT) { return true }
  }
  return false
}

func readPid() -> Int32 {
  guard let s = try? String(contentsOfFile: PID_FILE, encoding: .utf8),
        let pid = Int32(s.trimmingCharacters(in: .whitespacesAndNewlines)) else { return 0 }
  return pid
}
func writePid(_ pid: Int32) {
  try? FileManager.default.createDirectory(atPath: STATE_DIR, withIntermediateDirectories: true)
  try? "\(pid)\n".write(toFile: PID_FILE, atomically: true, encoding: .utf8)
}
func processAlive(_ pid: Int32) -> Bool { pid > 0 && kill(pid, 0) == 0 }

// MARK: - 状态

var statusItem: NSStatusItem!
var backendProc: Process?
var intentionalStop = false
var isRestarting = false
var isHealthy = false

var statusLabel = "" {
  didSet { DispatchQueue.main.async { refreshStatusItem() } }
}

func refreshStatusItem() {
  guard let btn = statusItem?.button else { return }
  let symbolName: String
  if !isHealthy {
    symbolName = "exclamationmark.triangle.fill"
  } else if !statusLabel.isEmpty {
    symbolName = "arrow.triangle.2.circlepath"
  } else {
    symbolName = "chart.bar.fill"
  }
  let cfg = NSImage.SymbolConfiguration(pointSize: 13, weight: .semibold)
  func image(_ name: String) -> NSImage? {
    NSImage(systemSymbolName: name, accessibilityDescription: APP_NAME)?
      .withSymbolConfiguration(cfg)
  }
  let img = image(symbolName) ?? image("chart.bar.fill")
  img?.isTemplate = true
  img?.size = NSSize(width: 18, height: 18)
  btn.image = img
  btn.imagePosition = .imageOnly
  btn.title = ""
  btn.toolTip = statusLabel.isEmpty
    ? (isHealthy ? "\(APP_NAME) — 运行中" : "\(APP_NAME) — 服务异常")
    : "\(APP_NAME) — \(statusLabel)"
}

func setHealthy() { isHealthy = true; statusLabel = "" }
func setBusy(_ text: String) { isHealthy = true; statusLabel = text }
func setCrashed() {
  isHealthy = false
  statusLabel = "⚠"
  notify(title: "\(APP_NAME)：服务已停止", msg: "点菜单「重启服务」恢复。")
}
func setBuildFailed() { isHealthy = false; statusLabel = "✗" }

// MARK: - 服务控制

func startService(silent: Bool = false) {
  intentionalStop = false
  if portAlive() {
    setHealthy()
    if !silent { openPanel() }
    return
  }
  guard FileManager.default.isExecutableFile(atPath: PYTHON_BIN) else {
    setCrashed()
    showError("\(APP_NAME)：缺少 Python",
              "未找到 \(PYTHON_BIN)\n\n系统 Python 没有 fastapi，必须用这个 pyenv 版本。")
    return
  }
  guard FileManager.default.fileExists(atPath: SERVER_SCRIPT) else {
    setCrashed()
    showError("\(APP_NAME)：缺少服务脚本", "未找到 \(SERVER_SCRIPT)")
    return
  }

  setBusy("启动…")
  let p = Process()
  p.executableURL = URL(fileURLWithPath: PYTHON_BIN)
  p.arguments = [SERVER_SCRIPT]
  p.currentDirectoryPath = PROJECT_DIR
  p.environment = ["PATH": PATH_ENV, "HOME": HOME, "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"]
  p.standardOutput = fileHandleForLog(LOG_FILE)
  p.standardError = fileHandleForLog(LOG_FILE)
  p.terminationHandler = { proc in
    if !intentionalStop && !isRestarting && !portAlive() { setCrashed() }
  }
  backendProc = p
  do { try p.run() } catch {
    setCrashed()
    showError("\(APP_NAME)：启动失败",
              "无法执行 Python：\n\(error.localizedDescription)\n\n脚本：\(SERVER_SCRIPT)")
    return
  }
  writePid(p.processIdentifier)

  DispatchQueue.global(qos: .userInitiated).async {
    var ok = false
    for _ in 0..<60 {
      if portAlive() { ok = true; break }
      Thread.sleep(forTimeInterval: 0.5)
    }
    if ok {
      setHealthy()
      if !silent { self_openPanel() }
    } else {
      setCrashed()
      if !silent {
        showError("\(APP_NAME)：启动失败",
                  "端口 \(PORT) 30 秒内未就绪。\n\n常见原因：\n• 端口被占用\n• 依赖缺失（fastapi/uvicorn）\n• 脚本报错\n\n点「查看运行日志」定位。")
      }
    }
  }
}

func stopService() {
  intentionalStop = true
  if let p = backendProc, p.isRunning {
    p.terminate()
    var waited = 0.0
    while p.isRunning && waited < 1.0 { Thread.sleep(forTimeInterval: 0.05); waited += 0.05 }
    if p.isRunning { killProcessTree(rootPid: p.processIdentifier) }
  }
  let pidInFile = readPid()
  if processAlive(pidInFile) { killProcessTree(rootPid: pidInFile) }
  killByProjectScript()
  killPort()
  for _ in 0..<20 {
    if !portAlive() && !projectScriptAlive() { break }
    Thread.sleep(forTimeInterval: 0.1)
    killByProjectScript()
    killPort()
  }
  try? FileManager.default.removeItem(atPath: PID_FILE)
  backendProc = nil
  intentionalStop = false
  isHealthy = false
  statusLabel = ""
}

func restartService() {
  if isRestarting { return }
  isRestarting = true
  setBusy("重启…")
  DispatchQueue.global(qos: .userInitiated).async {
    if let p = backendProc, p.isRunning { killProcessTree(rootPid: p.processIdentifier) }
    backendProc = nil
    killPort()
    intentionalStop = false
    startService(silent: true)
    DispatchQueue.main.async { isRestarting = false }
  }
}

func healthSummary() -> String? {
  let (code, out) = runCommand("/usr/bin/curl", args: ["-s", "--max-time", "3", "http://127.0.0.1:\(PORT)/api/health"], cwd: nil)
  guard code == 0,
        let data = out.data(using: .utf8),
        let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let ok = obj["ok"] as? Bool, ok else { return nil }
  let today = obj["today"] as? String ?? "?"
  let isolated = obj["stateIsolated"] as? Bool ?? false
  return "\(today) · \(isolated ? "隔离账本" : "真账本")"
}

func showStatus() {
  DispatchQueue.global(qos: .userInitiated).async {
    let alive = portAlive()
    var lines: [String] = []
    if alive {
      lines.append("状态：运行中")
      lines.append("端口：\(PORT)")
      lines.append("面板：\(PANEL_URL)")
      if let s = healthSummary() { lines.append("数据：\(s)") }
      else { lines.append("数据：无法获取（/api/health 无响应）") }
      let pid = readPid()
      if pid > 0 { lines.append("进程 PID：\(pid)") }
    } else {
      lines.append("状态：未运行")
      lines.append("端口：\(PORT) 未监听")
      lines.append("")
      lines.append("点「启动服务」可拉起服务。")
    }
    if alive { setHealthy() } else { setCrashed() }
    showInfo("\(APP_NAME)：服务状态", lines.joined(separator: "\n"))
  }
}

func openPanel() { self_openPanel() }
func self_openPanel() {
  if let url = URL(string: PANEL_URL) { NSWorkspace.shared.open(url) }
}

// MARK: - 数据操作

// 生成今日静态快照：调 POST /api/snapshot，成功后打开生成的单文件 HTML。
func generateSnapshot() {
  DispatchQueue.global(qos: .userInitiated).async {
    setBusy("生成快照…")
    let (code, out) = runCommand("/usr/bin/curl", args: [
      "-s", "--max-time", "60", "-X", "POST",
      "http://127.0.0.1:\(PORT)/api/snapshot",
      "-H", "Content-Type: application/json", "-d", "{}"
    ], cwd: nil)
    guard code == 0, let data = out.data(using: .utf8),
          let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
      setHealthy()
      showError("\(APP_NAME)：生成快照失败", "无法调用 /api/snapshot。\n\n先点「状态自检」确认服务在跑。")
      return
    }
    let ok = obj["ok"] as? Bool ?? false
    let date = obj["date"] as? String ?? "?"
    let kb = obj["kb"] as? Double ?? 0
    let urlPath = obj["url"] as? String ?? ""
    let reason = obj["reason"] as? String ?? ""
    if ok && !urlPath.isEmpty {
      setHealthy()
      if let url = URL(string: "http://127.0.0.1:\(PORT)" + urlPath) { NSWorkspace.shared.open(url) }
      notify(title: "\(APP_NAME)：快照已生成", msg: "\(date) · \(Int(kb)) KB · 已在新标签打开")
    } else {
      setHealthy()
      showInfo("\(APP_NAME)：快照未生成", "日期 \(date)\n原因：\(reason.isEmpty ? "未知" : reason)")
    }
  }
}

// MARK: - 定时任务（launchd）

// 安装 / 卸载 / 查看状态都走 packaging/mac/launchd/install.sh——
// 那是这份配置的唯一实现，App 里不再拼一遍 plist。
func launchdAction(_ args: [String], title: String) {
  guard FileManager.default.fileExists(atPath: LAUNCHD_SCRIPT) else {
    showError("\(APP_NAME)：\(title)失败", "找不到脚本：\n\(LAUNCHD_SCRIPT)")
    return
  }
  DispatchQueue.global(qos: .userInitiated).async {
    setBusy(title)
    let (code, out) = runCommand("/bin/bash", args: [LAUNCHD_SCRIPT] + args, cwd: PROJECT_DIR)
    setHealthy()
    let text = out.trimmingCharacters(in: .whitespacesAndNewlines)
    if code != 0 {
      showError("\(APP_NAME)：\(title)失败", text.isEmpty ? "退出码 \(code)" : text)
      return
    }
    showInfo("\(APP_NAME)：\(title)", text.isEmpty ? "完成" : text)
  }
}

// 触发数据维护：POST /api/fetch（抓 K 线）或 /api/run（执行扫描）。
func postEndpoint(_ path: String, title: String, body: String) {
  DispatchQueue.global(qos: .userInitiated).async {
    setBusy(title)
    let (code, _) = runCommand("/usr/bin/curl", args: [
      "-s", "--max-time", "120", "-X", "POST",
      "http://127.0.0.1:\(PORT)" + path,
      "-H", "Content-Type: application/json", "-d", body
    ], cwd: nil)
    setHealthy()
    if code != 0 {
      showError("\(APP_NAME)：\(title)失败", "无法调用 \(path)。\n\n先点「状态自检」确认服务在跑。")
      return
    }
    notify(title: "\(APP_NAME)：\(title)已提交", msg: "详见页面进度条。")
    self_openPanel()
  }
}

// MARK: - 日志与目录

func openLog() {
  if !FileManager.default.fileExists(atPath: LOG_FILE) {
    FileManager.default.createFile(atPath: LOG_FILE, contents: nil)
  }
  NSWorkspace.shared.open(URL(fileURLWithPath: LOG_FILE))
}
func openStateDir() { NSWorkspace.shared.open(URL(fileURLWithPath: STATE_DIR)) }
func openProjectDir() { NSWorkspace.shared.open(URL(fileURLWithPath: PROJECT_DIR)) }

// MARK: - 结果展示（对话框 + 通知两套，各司其职）

func showInfo(_ title: String, _ message: String, copyToClipboard: String? = nil) {
  if let s = copyToClipboard {
    let pb = NSPasteboard.general
    pb.clearContents()
    pb.setString(s, forType: .string)
  }
  DispatchQueue.main.async {
    NSApp.activate(ignoringOtherApps: true)
    let alert = NSAlert()
    alert.messageText = title
    alert.informativeText = message
    alert.alertStyle = .informational
    alert.addButton(withTitle: "好")
    alert.runModal()
  }
}

func showError(_ title: String, _ message: String) {
  DispatchQueue.main.async {
    NSApp.activate(ignoringOtherApps: true)
    let alert = NSAlert()
    alert.messageText = title
    alert.informativeText = message
    alert.alertStyle = .warning
    alert.addButton(withTitle: "好")
    alert.runModal()
  }
}

func requestNotificationPermission() {
  UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
}
func notify(title: String, msg: String) {
  let content = UNMutableNotificationContent()
  content.title = title
  content.body = msg
  content.sound = .default
  UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil))
}

// MARK: - 单实例（flock 原子互斥）

var lockFD: Int32 = -1
func acquireSingleInstanceLock() -> Bool {
  let fd = open(LOCK_PATH, O_CREAT | O_RDWR | O_CLOEXEC, 0o644)
  if fd < 0 { return false }
  if flock(fd, LOCK_EX | LOCK_NB) != 0 { close(fd); return false }
  let pidStr = "\(ProcessInfo.processInfo.processIdentifier)\n"
  ftruncate(fd, 0)
  pidStr.withCString { _ = write(fd, $0, pidStr.utf8.count) }
  fsync(fd)
  lockFD = fd
  return true
}
func releaseSingleInstanceLock() {
  if lockFD >= 0 { flock(lockFD, LOCK_UN); close(lockFD); lockFD = -1 }
}

// MARK: - 菜单

class MenuController: NSObject {
  @objc func actStart(_ s: Any) { startService() }
  @objc func actStop(_ s: Any) { stopService() }
  @objc func actRestart(_ s: Any) { restartService() }
  @objc func actStatus(_ s: Any) { showStatus() }

  @objc func actPanel(_ s: Any) { openPanel() }
  @objc func actLedger(_ s: Any) { if let u = URL(string: LEDGER_URL) { NSWorkspace.shared.open(u) } }
  @objc func actSnapshotIndex(_ s: Any) { if let u = URL(string: SNAPSHOT_INDEX_URL) { NSWorkspace.shared.open(u) } }

  @objc func actSnapshot(_ s: Any) { generateSnapshot() }
  @objc func actFetch(_ s: Any) { postEndpoint("/api/fetch", title: "同步行情", body: "{}") }
  @objc func actScan(_ s: Any) { postEndpoint("/api/run", title: "执行扫描", body: "{\"write\":true,\"level\":\"all\"}") }

  @objc func actTimerStatus(_ s: Any) { launchdAction(["--status"], title: "定时任务状态") }
  @objc func actTimerInstall(_ s: Any) { launchdAction([], title: "安装定时任务") }
  @objc func actTimerUninstall(_ s: Any) { launchdAction(["--uninstall"], title: "卸载定时任务") }

  @objc func actLog(_ s: Any) { openLog() }
  @objc func actStateDir(_ s: Any) { openStateDir() }
  @objc func actProjectDir(_ s: Any) { openProjectDir() }

  @objc func actQuit(_ s: Any) { performShutdown() }
}

var shutdownDone = false
func performShutdown() {
  if shutdownDone { return }
  shutdownDone = true
  stopService()
  releaseSingleInstanceLock()
  try? FileManager.default.removeItem(atPath: LOCK_PATH)
  exit(0)
}

func installSignalHandlers() {
  for sig in [SIGTERM, SIGINT, SIGHUP] {
    signal(sig, { _ in performShutdown() })
  }
}

let menuController = MenuController()

func item(_ title: String, _ action: Selector, key: String = "") -> NSMenuItem {
  let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
  i.target = menuController
  return i
}

func buildMenu() -> NSMenu {
  let m = NSMenu()
  m.addItem(item("启动服务", #selector(MenuController.actStart)))
  m.addItem(item("停止服务", #selector(MenuController.actStop)))
  m.addItem(item("重启服务", #selector(MenuController.actRestart)))
  m.addItem(item("状态自检", #selector(MenuController.actStatus)))
  m.addItem(.separator())

  m.addItem(item("打开观察台", #selector(MenuController.actPanel)))
  m.addItem(item("打开账本", #selector(MenuController.actLedger)))
  m.addItem(item("快照索引", #selector(MenuController.actSnapshotIndex)))
  m.addItem(.separator())

  m.addItem(item("生成今日快照", #selector(MenuController.actSnapshot)))
  m.addItem(item("同步行情（抓 K 线）", #selector(MenuController.actFetch)))
  m.addItem(item("执行扫描（写账本）", #selector(MenuController.actScan)))
  m.addItem(.separator())

  let timerItem = NSMenuItem(title: "定时任务", action: nil, keyEquivalent: "")
  let timerMenu = NSMenu()
  timerMenu.addItem(item("状态与日志", #selector(MenuController.actTimerStatus)))
  timerMenu.addItem(item("安装（每分钟敲 tick）", #selector(MenuController.actTimerInstall)))
  timerMenu.addItem(item("卸载", #selector(MenuController.actTimerUninstall)))
  timerItem.submenu = timerMenu
  m.addItem(timerItem)
  m.addItem(.separator())

  m.addItem(item("查看运行日志", #selector(MenuController.actLog)))
  m.addItem(item("打开状态目录", #selector(MenuController.actStateDir)))
  m.addItem(item("在访达中显示项目", #selector(MenuController.actProjectDir)))
  m.addItem(.separator())

  m.addItem(item("退出", #selector(MenuController.actQuit), key: "q"))
  return m
}

// MARK: - AppDelegate

class AppDelegate: NSObject, NSApplicationDelegate, UNUserNotificationCenterDelegate {
  func applicationDidFinishLaunching(_ notification: Notification) {
    UNUserNotificationCenter.current().delegate = self
    requestNotificationPermission()
    if !looksLikeProject(PROJECT_DIR) {
      setBuildFailed()
      showError("\(APP_NAME)：找不到项目目录",
                """
                期望的项目根不在：
                \(PROJECT_DIR)

                请把 \(APP_NAME).app 放回项目内（如 packaging/mac/），
                或把项目放到 ~/Documents/Project/im
                """)
      return
    }
    if portAlive() { setHealthy() }
    else { startService(silent: true) }
  }
  func userNotificationCenter(_ center: UNUserNotificationCenter,
                              willPresent notification: UNNotification,
                              withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
    completionHandler([.banner, .sound])
  }
  func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
    openPanel()
    return true
  }
  func applicationWillTerminate(_ notification: Notification) {
    stopService()
    releaseSingleInstanceLock()
    try? FileManager.default.removeItem(atPath: LOCK_PATH)
  }
}

// MARK: - 入口

let gotLock = acquireSingleInstanceLock()
if !gotLock { exit(0) }

installSignalHandlers()

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)

statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
refreshStatusItem()
statusItem.menu = buildMenu()

app.run()
