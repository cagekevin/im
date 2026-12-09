# =====================================================================
# 美股复盘系统 — 一键启动器 (launch-all)  [Windows / PowerShell]
# ---------------------------------------------------------------------
# 依次拉起：复盘服务 (:8765，跑 l3-analysis/trading_system/server/app.py)
#
# 运行方式（Windows）：
#   powershell -ExecutionPolicy Bypass -File .\launch-all.ps1     # 控制台模式，便于调试
#   或双击 build-exe.ps1 生成的 复盘终端.exe                      # 静默模式，常驻系统托盘
#
# 行为：启动复盘服务(:8765) → 打开观察台 → 常驻右下角托盘。
#       右键托盘图标可 打开观察台 / 重启服务 / 打开日志目录 / 退出。
#       服务掉线会自动重启；连续失败 3 次则停止重试并弹气泡报警，避免无限重试刷爆日志。
#       点「退出」会连同 python 进程树一并清理，不留孤儿进程。
#       单实例：基于系统命名 Mutex，进程崩溃/断电自动释放，绝无重复实例。
#
# 本文件结构完全对齐 maomao/packaging/windows/launch-all.ps1。
# 与它的差异只有三处（服务形态不同导致）：
#   1. Start-LocalTool 起 python（app.py）而不是 node（dist/index.js）
#   2. 没有 npm 构建 —— 删掉 Get-NpmCliPath/Start-NodeToLogFile/Invoke-Npm/
#      Ensure-NodeEnvironment/Invoke-SilentBuild/Start-BuildPollTimer/
#      Start-RestartServiceSilently 与两个「构建」菜单项
#   3. 没有 PWA —— Open-Canvas 用默认浏览器打开
# 其余函数逐字保留。
# =====================================================================

$ErrorActionPreference = "Continue"
# 脚本已收拢到 packaging/windows/；项目根 = 脚本目录上两级（本目录不持项目内容）。
# ps2exe 编译的 exe 不提供 $PSScriptRoot；此时优先取 exe 自身所在目录，
# 避免因启动工作目录不同（快捷方式/脚本调用/资源管理器以外的双击场景）把项目根算错。
if ($PSScriptRoot) {
    $ScriptDir = $PSScriptRoot
} else {
    try { $ScriptDir = Split-Path -Parent ([System.Diagnostics.Process]::GetCurrentProcess().MainModule.FileName) } catch { }
    if (-not $ScriptDir) { $ScriptDir = $PWD.Path }
}
$ProjectRoot = [System.IO.Path]::GetFullPath((Join-Path $ScriptDir "..\.."))
Set-Location -Path $ProjectRoot

# ── ⚙️ 全局配置 ──
$Config = @{
    LocalTool = @{ Port = 8765; Name = "复盘服务" }
}
$script:ServerScript = Join-Path $ProjectRoot "l3-analysis\trading_system\server\app.py"
$script:SchedulePs1  = Join-Path $ProjectRoot "packaging\windows\schedule\install.ps1"

$script:MutexName = "ImReviewTray_SingleInstance"
$script:AppMutex  = $null

# ── 🚦 自动重启策略 ──
# 连续失败达到上限就停止重试：服务若因配置错误起不来，
# 无限重试只会每 5 秒刷日志 + 产生僵尸进程，不如停下来报警让你处理。
$script:LocalToolPid   = 0    # 当前 python 进程 PID，退出时按【进程树】清理
$script:FailCount      = 0    # 连续启动失败次数（成功一次即归零）
$script:MaxAutoRestart = 3    # 连续失败上限
# ── 🚦 重启/崩溃状态（对齐 Mac main.swift 的 intentionalStop / isRestarting / isHealthy）──
$script:IsRestarting   = $false # 是否正在重启：期间健康巡检跳过，避免误杀新进程
$script:Crashed        = $false # 服务是否处于崩溃/掉线未恢复：true 时托盘文字改「已停止」

# ── 🧷 Job Object：进程清理的兜底保障 ──
$script:JobHandle = [IntPtr]::Zero
$script:JobReady  = $false

# =====================================================================
# ── 🛠️ 核心辅助函数 ──
# =====================================================================

function Write-Log {
    param([string]$Message, [string]$Level = "Info")
    # 静默模式：打包成 -noConsole 的 exe 后没有控制台，ps2exe 会把 Write-Host 逐条弹成 MessageBox，
    # 因此在静默模式下改为写入日志文件（logs\launcher.log），实现完全无弹窗。
    if ($global:ImReviewSilent) {
        try {
            $logDir = Join-Path $ProjectRoot "logs"
            if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
            $line = "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')][$Level] $Message"
            Add-Content -Path (Join-Path $logDir "launcher.log") -Value $line -Encoding UTF8
        } catch { }
        return
    }
    $colors = @{ "Info"="Cyan"; "Success"="Green"; "Warn"="Yellow"; "Error"="Red"; "Dim"="DarkGray" }
    Write-Host $Message -ForegroundColor $colors[$Level]
}

# ── 🔒 单实例（系统命名 Mutex）──
# 相比旧的 PID 文件锁：进程崩溃/断电时由操作系统自动释放，无残留文件；
# 也不会因 PID 被系统复用给无关进程而误判，更不需要按进程名猜。
function Acquire-SingleInstance {
    $createdNew = $false
    try {
        $script:AppMutex = New-Object System.Threading.Mutex($true, $script:MutexName, [ref]$createdNew)
        if ($createdNew) { return $true }
        # 已被占用：说明已有实例在运行
        try { $script:AppMutex.Dispose() } catch { }
        $script:AppMutex = $null
        return $false
    } catch {
        # 创建失败（权限等异常）时放行，不阻塞启动
        Write-Log "  ⚠️ 单实例检测不可用，继续启动：$($_.Exception.Message)" "Warn"
        return $true
    }
}

function Release-SingleInstance {
    if ($null -ne $script:AppMutex) {
        try { $script:AppMutex.ReleaseMutex() } catch { }
        try { $script:AppMutex.Dispose() } catch { }
        $script:AppMutex = $null
    }
}

# ── 🌲 按进程树结束（/T 连带子进程）──
# python 可能经由 uvicorn 等包装层拉起子进程，只杀主进程会留下孤儿。
# 对齐 Mac：Mac 的 stopBackend 先 graceful TERM（p.terminate + 等 1s）再递归 SIGKILL。
# Windows 侧没有 SIGTERM，用 taskkill 先「不带 /F」发 WM_CLOSE/控制台 Ctrl+C 式优雅退出并短暂等待，
# 再逐个 /F 强杀存活进程。判据必须是**整棵树**，不能只看根 PID：
# 根进程（cmd）先退、子进程（python）还活着时，只看根 PID 会漏掉孤儿，端口就一直被占着。
function Get-ProcessTreeIds {
    param([int]$ProcessId)
    $ids = New-Object 'System.Collections.Generic.List[int]'
    $queue = New-Object 'System.Collections.Generic.Queue[int]'
    $queue.Enqueue($ProcessId)
    $all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
    while ($queue.Count -gt 0) {
        $cur = $queue.Dequeue()
        if ($cur -le 0 -or $ids.Contains($cur)) { continue }
        $ids.Add($cur)
        foreach ($p in $all) {
            if ($p.ParentProcessId -eq $cur) { $queue.Enqueue([int]$p.ProcessId) }
        }
    }
    return $ids
}

function Stop-ProcessTree {
    param([int]$ProcessId)
    if ($ProcessId -le 0) { return }
    try {
        $treeIds = @(Get-ProcessTreeIds -ProcessId $ProcessId)
        # 第一阶段：优雅关闭整棵进程树（不 /F）
        $null = & taskkill.exe /PID $ProcessId /T 2>&1
        # 短暂等待优雅退出完成（对齐 Mac 等 1s）；判据是整棵树都死光
        $deadline = (Get-Date).AddSeconds(1)
        while ((Get-Date) -lt $deadline) {
            $alive = $false
            foreach ($id in $treeIds) {
                if (Get-Process -Id $id -ErrorAction SilentlyContinue) { $alive = $true; break }
            }
            if (-not $alive) { break }
            Start-Sleep -Milliseconds 50
        }
        # 第二阶段：逐个强杀存活进程，包括根已退出但遗留下来的子进程
        foreach ($id in $treeIds) {
            if (Get-Process -Id $id -ErrorAction SilentlyContinue) {
                try { $null = & taskkill.exe /PID $id /F 2>&1 } catch { }
            }
        }
    } catch {
        try { $null = & taskkill.exe /PID $ProcessId /T /F 2>&1 } catch { }
    }
}

# ── 🧷 Windows Job Object（进程清理的兜底保障）──
# 为什么需要：finally 只在【正常退出】时执行。一旦本程序被强杀(Stop-Process -Force)、
# 崩溃、或被任务管理器结束，finally 根本不会跑，python 及其子进程就会变成孤儿并继续占着 8765。
# 解法：把 python 加入 Job Object 并设 JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE。
#       本进程一旦消失（任何原因），Windows 内核会自动终止 Job 内所有进程 —— 兜底 100% 可靠。
function Ensure-JobObject {
    if ($script:JobReady) { return $script:JobHandle }
    $script:JobReady = $false
    try {
        if (-not ('ImReviewJobObject' -as [type])) {
            Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public class ImReviewJobObject
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);

    [DllImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetInformationJobObject(IntPtr hJob, int infoClass, IntPtr lpInfo, uint cbInfo);

    [DllImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    public static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

    [StructLayout(LayoutKind.Sequential)]
    private struct JOBOBJECT_BASIC_LIMIT_INFORMATION
    {
        public long PerProcessUserTimeLimit;
        public long PerJobUserTimeLimit;
        public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize;
        public UIntPtr MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass;
        public uint SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct IO_COUNTERS
    {
        public ulong ReadOperationCount;
        public ulong WriteOperationCount;
        public ulong OtherOperationCount;
        public ulong ReadTransferCount;
        public ulong WriteTransferCount;
        public ulong OtherTransferCount;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    {
        public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
        public IO_COUNTERS IoInfo;
        public UIntPtr ProcessMemoryLimit;
        public UIntPtr JobMemoryLimit;
        public UIntPtr PeakProcessMemoryUsed;
        public UIntPtr PeakJobMemoryUsed;
    }

    private const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000;
    private const int JobObjectExtendedLimitInformation = 9;

    public static IntPtr CreateKillOnCloseJob()
    {
        IntPtr hJob = CreateJobObject(IntPtr.Zero, null);
        if (hJob == IntPtr.Zero) return IntPtr.Zero;

        JOBOBJECT_EXTENDED_LIMIT_INFORMATION info = new JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;

        int size = Marshal.SizeOf(typeof(JOBOBJECT_EXTENDED_LIMIT_INFORMATION));
        IntPtr ptr = Marshal.AllocHGlobal(size);
        try
        {
            Marshal.StructureToPtr(info, ptr, false);
            if (!SetInformationJobObject(hJob, JobObjectExtendedLimitInformation, ptr, (uint)size))
            {
                return IntPtr.Zero;
            }
        }
        finally
        {
            Marshal.FreeHGlobal(ptr);
        }
        return hJob;
    }
}
'@
        }
        $script:JobHandle = [ImReviewJobObject]::CreateKillOnCloseJob()
        $script:JobReady  = ($script:JobHandle -ne [IntPtr]::Zero)
        if ($script:JobReady) {
            Write-Log "  🧷 进程回收保障已启用 (Job Object)" "Dim"
        } else {
            Write-Log "  ⚠️ Job Object 创建失败，退出时将依赖进程树清理" "Warn"
        }
    } catch {
        Write-Log "  ⚠️ Job Object 不可用（不影响启动，退出时回退到进程树清理）：$($_.Exception.Message)" "Warn"
    }
    return $script:JobHandle
}

# ── 📡 网络与端口探测 ──
function Clear-Port {
    param([int]$Port)
    $connections = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue
    if ($connections) {
        Write-Log "  🧹 端口 $Port 被占用，正在清理旧进程..." "Warn"
        $connections.OwningProcess | Sort-Object -Unique | ForEach-Object {
            Stop-ProcessTree -ProcessId $_
        }
        $deadline = (Get-Date).AddSeconds(5)
        while ((Get-Date) -lt $deadline -and (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)) {
            Start-Sleep -Milliseconds 200
        }
    }
}

function Test-PortStatus {
    param([int]$Port, [string]$Name, [switch]$Quiet)
    $isAlive = [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if (-not $Quiet) {
        if ($isAlive) { Write-Log "  ● $Name (端口 $Port): 运行中" "Success" }
        else { Write-Log "  ○ $Name (端口 $Port): 已关闭" "Dim" }
    }
    return $isAlive
}

function Wait-PortReady {
    param([int]$Port, [int]$TimeoutSec = 20)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-PortStatus -Port $Port -Quiet) { return $true }
        Start-Sleep -Milliseconds 300
    }
    return $false
}

# ── 🐍 定位 Python ──
# 本项目要用装了 fastapi/uvicorn 的解释器。按顺序取第一个能 import 成功的：
#   1) 项目 .venv  —— 用户自己装的虚拟环境优先
#   2) PATH 里的 python —— 系统安装的
# 不用 Start-Process -NoNewWindow 探测：-noConsole 的 exe 没有控制台，
# Start-Process 依赖控制台会静默失败（实测），导致永远找不到 Python。
# 这里用 .NET ProcessStartInfo + CreateNoWindow（maomao 的 Start-NodeToLogFile 同款写法）。
function Find-Python {
    $cands = @()
    $venv = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (Test-Path $venv) { $cands += $venv }
    foreach ($name in @("python.exe", "python3.exe")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notlike "*WindowsApps*") { $cands += $cmd.Source }
    }
    foreach ($c in $cands) {
        if (-not (Test-Path $c)) { continue }
        try {
            $psi = New-Object System.Diagnostics.ProcessStartInfo
            $psi.FileName = $c
            $psi.Arguments = '-c "import fastapi, uvicorn"'
            $psi.WorkingDirectory = $ProjectRoot
            $psi.UseShellExecute = $false
            $psi.CreateNoWindow = $true
            $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
            $psi.RedirectStandardOutput = $true
            $psi.RedirectStandardError = $true
            $p = New-Object System.Diagnostics.Process
            $p.StartInfo = $psi
            if (-not $p.Start()) { continue }
            # 必须先读空管道再 WaitForExit，否则输出多了会死锁
            $null = $p.StandardOutput.ReadToEnd()
            $null = $p.StandardError.ReadToEnd()
            $p.WaitForExit(20000) | Out-Null
            if ($p.HasExited -and $p.ExitCode -eq 0) { return $c }
        } catch { }
    }
    return $null
}

# ── 🌐 打开观察台 ──
# 复盘系统没有 PWA，直接用默认浏览器打开。
function Open-Canvas {
    $url = "http://127.0.0.1:$($Config.LocalTool.Port)/"
    Write-Log "  🌐 打开观察台 $url" "Info"
    Start-Process $url
}

# =====================================================================
# ── 🚀 业务功能模块 ──
# =====================================================================

# ── 📡 HTTP 调用（状态自检 / 快照 / 抓数 / 扫描都走这里）──
function Invoke-Api {
    param(
        [string]$Path,
        [string]$Method = "GET",
        [string]$Body = "{}",
        [int]$TimeoutSec = 180
    )
    $url = "http://127.0.0.1:$($Config.LocalTool.Port)$Path"
    try {
        if ($Method -eq "GET") {
            return Invoke-RestMethod -Uri $url -Method Get -TimeoutSec $TimeoutSec -ErrorAction Stop
        }
        return Invoke-RestMethod -Uri $url -Method Post -Body $Body `
            -ContentType "application/json" -TimeoutSec $TimeoutSec -ErrorAction Stop
    } catch {
        Write-Log "  ⚠️ 调用 $Path 失败：$($_.Exception.Message)" "Warn"
        return $null
    }
}

# ── ⏰ 定时任务（走 schedule\install.ps1，唯一实现）──
function Invoke-ScheduleAction {
    param([string]$ScriptArgs, [string]$Title)
    if (-not (Test-Path $script:SchedulePs1)) {
        if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(6000, "复盘终端", "找不到脚本：$($script:SchedulePs1)", [System.Windows.Forms.ToolTipIcon]::Error) }
        return
    }
    Write-Log "⏰ $Title ..." "Info"
    try {
        # 用 .NET ProcessStartInfo：-noConsole exe 里 Start-Process -NoNewWindow 会静默失败
        $ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $ps
        $psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$($script:SchedulePs1)`" $ScriptArgs"
        $psi.WorkingDirectory = $ProjectRoot
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $p = New-Object System.Diagnostics.Process
        $p.StartInfo = $psi
        if (-not $p.Start()) {
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(6000, "复盘终端", "无法启动 powershell.exe", [System.Windows.Forms.ToolTipIcon]::Error) }
            return
        }
        $out = $p.StandardOutput.ReadToEnd()
        $err = $p.StandardError.ReadToEnd()
        $p.WaitForExit(120000) | Out-Null
        $text = "$out$err".Trim()
        if ($p.ExitCode -ne 0) {
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(10000, "复盘终端：$Title 失败", $(if ($text) { $text } else { "退出码 $($p.ExitCode)" }), [System.Windows.Forms.ToolTipIcon]::Error) }
        } else {
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(8000, "复盘终端：$Title", $(if ($text) { $text } else { "完成" }), [System.Windows.Forms.ToolTipIcon]::Info) }
        }
    } catch {
        if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(10000, "复盘终端：$Title 失败", $_.Exception.Message, [System.Windows.Forms.ToolTipIcon]::Error) }
    }
}

function Start-LocalTool {
    if (-not (Test-Path $script:ServerScript)) {
        Write-Log "❌ 未找到服务脚本: $($script:ServerScript)" "Error"
        return $false
    }

    # 找一个装了 fastapi/uvicorn 的 Python（项目 .venv 可能没装，系统 Python 装了）
    $py = Find-Python
    if (-not $py) {
        Write-Log "  ❌ 找不到装了 fastapi/uvicorn 的 Python。" "Error"
        Write-Log "     在项目根执行：python -m pip install fastapi uvicorn" "Error"
        return $false
    }

    Clear-Port -Port $Config.LocalTool.Port

    # 用 cmd 作重定向壳：stdout+stderr 直写 logs\server.log，全程 CreateNoWindow。
    # 不用 Process 的异步管道事件（ps2exe 下线程池回调无 runspace 会崩进程）。
    $logDir = Join-Path $ProjectRoot "logs"
    if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
    $serverLog = Join-Path $logDir "server.log"

    $inner = '"' + $py + '" "' + $script:ServerScript + '" >> "' + $serverLog + '" 2>&1'
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = Join-Path $env:SystemRoot "System32\cmd.exe"
    $psi.Arguments = '/d /s /c "' + $inner + '"'
    $psi.WorkingDirectory = $ProjectRoot
    $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    if (-not $psi.Environment.ContainsKey("PYTHONIOENCODING")) { $psi.Environment.Add("PYTHONIOENCODING", "utf-8") }
    if (-not $psi.Environment.ContainsKey("PYTHONUNBUFFERED")) { $psi.Environment.Add("PYTHONUNBUFFERED", "1") }

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    try { $null = $proc.Start() } catch {
        Write-Log "  ❌ 无法启动 python 进程：$($_.Exception.Message)" "Error"
        return $false
    }
    $script:LocalToolPid = $proc.Id

    # 加入 Job Object：本进程无论正常退出 / 崩溃 / 被强杀，python 及其子进程都会被系统回收
    $hJob = Ensure-JobObject
    if ($hJob -ne [IntPtr]::Zero) {
        try {
            $null = [ImReviewJobObject]::AssignProcessToJobObject($hJob, $proc.Handle)
        } catch { }
    }

    if (Wait-PortReady -Port $Config.LocalTool.Port -TimeoutSec 40) {
        Write-Log "  ✅ 复盘服务已启动 (PID=$($script:LocalToolPid)，日志: $serverLog)" "Success"
        return $true
    }
    Write-Log "  ❌ 复盘服务启动超时 (PID=$($script:LocalToolPid))，请查看 $serverLog" "Error"
    # 启动失败：立刻清掉半死的进程，避免它占着端口干扰后续重试
    Stop-ProcessTree -ProcessId $script:LocalToolPid
    $script:LocalToolPid = 0
    return $false
}

# ── 🛑 停止全部服务（杀进程树 + 兜底清端口 + 确认释放 + 释放单实例）──
function Stop-AllServices {
    Write-Log "正在停止全部服务..." "Warn"

    # 1) 按记录的 PID 杀整棵进程树（连带子进程，不留孤儿）
    if ($script:LocalToolPid -gt 0) {
        Write-Log "  🛑 结束服务进程树 (PID=$($script:LocalToolPid))" "Warn"
        Stop-ProcessTree -ProcessId $script:LocalToolPid
        $script:LocalToolPid = 0
    }

    # 2) 兜底：清掉仍占用端口的进程（例如上一次崩溃遗留、PID 已失效的情况）
    $port = $Config.LocalTool.Port
    $connections = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    if ($connections) {
        $connections.OwningProcess | Sort-Object -Unique | ForEach-Object {
            Stop-ProcessTree -ProcessId $_
        }
    }

    # 单实例先释放：即使端口没清干净，也要让下一次启动不被旧 Mutex 挡住
    Release-SingleInstance

    # 3) 确认端口真的释放；没释放就报出来，不许把"已停止"说成成功
    $deadline = (Get-Date).AddSeconds(3)
    while ((Get-Date) -lt $deadline -and
           (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
        Start-Sleep -Milliseconds 200
    }
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        Write-Log "  ❌ 端口 $port 仍被占用，退出未完成" "Error"
    } else {
        Write-Log "  ✅ 端口 $port 已释放" "Success"
        Write-Log "✅ 已停止全部服务" "Success"
    }
}

# ── 🐱 系统托盘常驻（右下角图标，右键菜单：打开观察台/重启/日志/退出）──
function Start-TrayDaemon {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing

    # 单实例：已有实例在跑时不再开第二个抢端口，而是直接把观察台打开再退出。
    # 判据只有一条：双击 = 打开观察台。已在运行也照样打开，不让双击变成"没反应"。
    if (-not (Acquire-SingleInstance)) {
        Write-Log "⚠️ 检测到已有实例在运行，直接打开观察台。" "Warn"
        Open-Canvas
        exit 0
    }

    Write-Log "📡 正在启动服务..." "Info"
    $null = Start-LocalTool
    Open-Canvas

    # 图标：**优先从 exe 自身提取**（内嵌在 exe 里，与路径无关，最可靠）。
    # 踩过的坑：原先优先读磁盘上的 review.ico，在 exe 里 $ScriptDir 可能算错或路径
    # 含特殊字符（.dsh 这类点开头的隐藏目录）时 New-Object Icon() 静默失败，
    # 结果托盘一片空白。exe 内嵌图标是编译时写进资源表的，不受任何路径影响。
    # 只有从 exe 提取失败时，才回退到磁盘文件。
    $trayIcon = $null
    try {
        $selfExe = [System.Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
        $trayIcon = [System.Drawing.Icon]::ExtractAssociatedIcon($selfExe)
    } catch {
        Write-Log "  ⚠️ 从 exe 提取图标失败：$($_.Exception.Message)" "Warn"
    }
    if ($null -eq $trayIcon) {
        $icoPath = Join-Path $ScriptDir "review.ico"
        if (Test-Path $icoPath) {
            try { $trayIcon = New-Object System.Drawing.Icon($icoPath) } catch {
                Write-Log "  ⚠️ 磁盘图标加载失败 $icoPath：$($_.Exception.Message)" "Warn"
            }
        }
    }
    if ($null -eq $trayIcon) {
        Write-Log "  ❌ 图标为空，托盘会是空白" "Error"
    }

    $notify = New-Object System.Windows.Forms.NotifyIcon
    $notify.Icon = $trayIcon
    $notify.Text = "复盘终端 — 运行中 (:$($Config.LocalTool.Port))"
    $notify.Visible = $true

    # ── 右键菜单 ──
    $menu = New-Object System.Windows.Forms.ContextMenuStrip

    $miOpen = New-Object System.Windows.Forms.ToolStripMenuItem("打开观察台")
    $miOpen.Font = New-Object System.Drawing.Font($miOpen.Font, [System.Drawing.FontStyle]::Bold)
    $miOpen.Add_Click({ Open-Canvas })
    $null = $menu.Items.Add($miOpen)

    $miRestart = New-Object System.Windows.Forms.ToolStripMenuItem("重启服务")
    $miRestart.Add_Click({
        # 防重入：已有重启在进行则忽略（对齐 Mac `if isRestarting { return }`）
        if ($script:IsRestarting) {
            Write-Log "  ⏳ 已有重启在进行，忽略手动重启请求。" "Warn"
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(3000, "复盘终端", "正在重启中，请稍候。", [System.Windows.Forms.ToolTipIcon]::Info) }
            return
        }
        Write-Log "🔄 手动重启服务..." "Warn"
        $script:IsRestarting = $true
        try {
            Stop-ProcessTree -ProcessId $script:LocalToolPid
            $script:LocalToolPid = 0
            Clear-Port -Port $Config.LocalTool.Port

            if (Start-LocalTool) {
                # 手动重启成功：恢复自动巡检（此前可能因失败被停掉）+ 复位崩溃态
                $script:FailCount = 0
                $script:Crashed    = $false
                if ($script:HealthTimer) { $script:HealthTimer.Start() }
                if ($script:NotifyIcon) {
                    $script:NotifyIcon.Text = "复盘终端 — 运行中 (:$($Config.LocalTool.Port))"
                    $script:NotifyIcon.ShowBalloonTip(3000, "复盘终端", "服务已重启", [System.Windows.Forms.ToolTipIcon]::Info)
                }
            } else {
                $script:Crashed = $true
                if ($script:NotifyIcon) {
                    $script:NotifyIcon.Text = "复盘终端 — 重启失败"
                    $script:NotifyIcon.ShowBalloonTip(6000, "复盘终端", "重启失败，请打开日志目录排查。", [System.Windows.Forms.ToolTipIcon]::Error)
                }
            }
        } finally {
            $script:IsRestarting = $false
        }
    })
    $null = $menu.Items.Add($miRestart)

    $miStatus = New-Object System.Windows.Forms.ToolStripMenuItem("状态自检")
    $miStatus.Add_Click({
        $lines = @()
        if (Test-PortStatus -Port $Config.LocalTool.Port -Quiet) {
            $lines += "状态：运行中"
            $lines += "端口：$($Config.LocalTool.Port)"
            $lines += "面板：http://127.0.0.1:$($Config.LocalTool.Port)/"
            $h = Invoke-Api -Path "/api/health" -TimeoutSec 5
            if ($h -and $h.ok) {
                $iso = if ($h.stateIsolated) { "隔离账本" } else { "真账本" }
                $lines += "数据：$($h.today) · $iso"
            } else {
                $lines += "数据：无法获取（/api/health 无响应）"
            }
            if ($script:LocalToolPid -gt 0) { $lines += "进程 PID：$($script:LocalToolPid)" }
        } else {
            $lines += "状态：未运行"
            $lines += "端口：$($Config.LocalTool.Port) 未监听"
            $lines += ""
            $lines += "点「重启服务」可拉起服务。"
        }
        [System.Windows.Forms.MessageBox]::Show(($lines -join "`n"), "复盘终端：服务状态",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Information) | Out-Null
    })
    $null = $menu.Items.Add($miStatus)

    $null = $menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))

    # ── 📸 数据（快照 / 抓数 / 扫描）──
    $miSnapshot = New-Object System.Windows.Forms.ToolStripMenuItem("生成今日快照")
    $miSnapshot.Add_Click({
        Write-Log "📸 生成今日快照..." "Info"
        $r = Invoke-Api -Path "/api/snapshot" -Method "POST" -Body "{}" -TimeoutSec 120
        if ($null -eq $r) {
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(6000, "复盘终端", "无法调用 /api/snapshot。先确认服务在跑。", [System.Windows.Forms.ToolTipIcon]::Error) }
            return
        }
        if ($r.ok -and $r.url) {
            Start-Process ("http://127.0.0.1:$($Config.LocalTool.Port)" + $r.url)
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(4000, "复盘终端", "快照已生成：$($r.date) · $([int]$r.kb) KB", [System.Windows.Forms.ToolTipIcon]::Info) }
        } else {
            $reason = if ($r.reason) { $r.reason } else { "未知" }
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(6000, "复盘终端", "快照未生成：$reason", [System.Windows.Forms.ToolTipIcon]::Warning) }
        }
    })
    $null = $menu.Items.Add($miSnapshot)

    $miFetch = New-Object System.Windows.Forms.ToolStripMenuItem("同步行情（抓 K 线）")
    $miFetch.Add_Click({
        Write-Log "🔄 同步行情..." "Info"
        $r = Invoke-Api -Path "/api/fetch" -Method "POST" -Body "{}" -TimeoutSec 300
        if ($null -eq $r) {
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(6000, "复盘终端", "无法调用 /api/fetch。先确认服务在跑。", [System.Windows.Forms.ToolTipIcon]::Error) }
            return
        }
        if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(4000, "复盘终端", "同步行情已提交，详见页面进度条。", [System.Windows.Forms.ToolTipIcon]::Info) }
        Open-Canvas
    })
    $null = $menu.Items.Add($miFetch)

    $miScan = New-Object System.Windows.Forms.ToolStripMenuItem("执行扫描（写账本）")
    $miScan.Add_Click({
        Write-Log "🔄 执行扫描..." "Info"
        $r = Invoke-Api -Path "/api/run" -Method "POST" -Body '{"write":true,"level":"all"}' -TimeoutSec 300
        if ($null -eq $r) {
            if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(6000, "复盘终端", "无法调用 /api/run。先确认服务在跑。", [System.Windows.Forms.ToolTipIcon]::Error) }
            return
        }
        if ($script:NotifyIcon) { $script:NotifyIcon.ShowBalloonTip(4000, "复盘终端", "执行扫描已提交，详见页面进度条。", [System.Windows.Forms.ToolTipIcon]::Info) }
        Open-Canvas
    })
    $null = $menu.Items.Add($miScan)

    $null = $menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))

    # ── ⏰ 定时任务（走 schedule\install.ps1，唯一实现）──
    $miTimerInstall = New-Object System.Windows.Forms.ToolStripMenuItem("定时任务：安装")
    $miTimerInstall.Add_Click({ Invoke-ScheduleAction -ScriptArgs "" -Title "安装定时任务" })
    $null = $menu.Items.Add($miTimerInstall)

    $miTimerUninstall = New-Object System.Windows.Forms.ToolStripMenuItem("定时任务：卸载")
    $miTimerUninstall.Add_Click({ Invoke-ScheduleAction -ScriptArgs "--uninstall" -Title "卸载定时任务" })
    $null = $menu.Items.Add($miTimerUninstall)

    $miTimerStatus = New-Object System.Windows.Forms.ToolStripMenuItem("定时任务：状态与日志")
    $miTimerStatus.Add_Click({ Invoke-ScheduleAction -ScriptArgs "-Status" -Title "定时任务状态" })
    $null = $menu.Items.Add($miTimerStatus)

    $null = $menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))

    $miLog = New-Object System.Windows.Forms.ToolStripMenuItem("打开日志目录")
    $miLog.Add_Click({
        $d = Join-Path $ProjectRoot "logs"
        if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
        Start-Process explorer.exe -ArgumentList $d
    })
    $null = $menu.Items.Add($miLog)

    $null = $menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))

    $miExit = New-Object System.Windows.Forms.ToolStripMenuItem("退出")
    $miExit.Add_Click({
        Write-Log "👋 通过托盘菜单退出，正在清理..." "Warn"
        # 只触发退出；清理动作统一交给下面的 finally，避免 Stop-AllServices 被重复执行
        [System.Windows.Forms.Application]::Exit()
    })
    $null = $menu.Items.Add($miExit)

    $notify.ContextMenuStrip = $menu
    $notify.Add_DoubleClick({ Open-Canvas })

    # 事件处理器（定时器/菜单回调）在独立作用域执行，用 script 级变量确保可靠访问
    $script:NotifyIcon  = $notify
    $script:HealthTimer = $timer = New-Object System.Windows.Forms.Timer

    # ── 健康检查（对齐 Mac 崩溃策略：通知 + 不无限自动重启，用户手动恢复）──
    # Mac 逻辑：后端进程非正常退出 → setCrashed()（灰图标+⚠+系统通知「后端已停止，点菜单重启服务恢复」），
    #          不自动重启，等用户手动「重启服务」。
    # Windows 对齐：用「端口掉线」替代「进程退出回调」做崩溃探测。掉线时：
    #   1) 若正处在重启（IsRestarting）则跳过，避免抢拉第二个进程（对齐 Mac isRestarting 守卫）；
    #   2) 首次掉线自动重试一次（缓解偶发抖动）；
    #   3) 重试失败 → 错误气泡「后端已停止」+ 停止自动重试（对齐 Mac 通知用户），
    #      之后不再无限刷重启，改由用户右键「重启服务」手动恢复。
    $timer.Interval = 5000
    $timer.Add_Tick({
        # 重启进行中：跳过巡检，避免空窗期误判为崩溃（对齐 Mac `if !isRestarting` 守卫）
        if ($script:IsRestarting) { return }

        if (-not (Test-PortStatus -Port $Config.LocalTool.Port -Name $Config.LocalTool.Name -Quiet)) {
            if ($script:Crashed) {
                # 已处于崩溃态且巡检仍掉线：不再刷重启，仅保持提示（Mac 亦不自动恢复）
                return
            }
            $script:FailCount++
            Write-Log "  ⚠️ $(Get-Date -Format 'HH:mm:ss') 服务掉线，正在重启（连续失败 $($script:FailCount)/$($script:MaxAutoRestart)）..." "Warn"

            if (Start-LocalTool) {
                $script:FailCount = 0        # 恢复即归零，偶发抖动可自动自愈
                $script:Crashed    = $false
                Write-Log "  ✅ 服务已恢复" "Success"
                if ($script:NotifyIcon) {
                    $script:NotifyIcon.Text = "复盘终端 — 运行中 (:$($Config.LocalTool.Port))"
                }
            } elseif ($script:FailCount -ge $script:MaxAutoRestart) {
                # 连败达上限：停止自动重试并报警（对齐 Mac「后端已停止，点菜单重启服务恢复」）
                $script:Crashed = $true
                $script:HealthTimer.Stop()
                Write-Log "  🛑 后端已停止。已停止自动重试，请右键图标→重启服务 或 打开日志目录排查。" "Error"
                if ($script:NotifyIcon) {
                    $script:NotifyIcon.Text = "复盘终端 — 后端已停止"
                    $script:NotifyIcon.ShowBalloonTip(10000, "复盘终端",
                        "后端已停止。请右键图标→重启服务恢复，或→打开日志目录排查。",
                        [System.Windows.Forms.ToolTipIcon]::Error)
                }
            }
        }
    })
    $timer.Start()

    Write-Log "🐱 已常驻系统托盘 (右下角)，右键图标可打开观察台 / 重启 / 退出" "Success"
    Write-Log "   🔒 本实例 PID=$PID" "Dim"

    try {
        [System.Windows.Forms.Application]::Run((New-Object System.Windows.Forms.ApplicationContext))
    } finally {
        $timer.Stop()
        $timer.Dispose()
        $notify.Visible = $false
        $notify.Dispose()
        $menu.Dispose()
        Stop-AllServices
    }
}

# ── 入口 ──
# 统一为系统托盘形态：右键图标可 打开观察台 / 重启服务 / 打开日志目录 / 退出。
# 静默模式（打包成 exe 时由 build-exe.ps1 注入 $global:ImReviewSilent）：日志写文件，零弹窗零窗口。
# 直接运行本 ps1 时：日志打印到控制台，行为完全一致，便于调试。
Start-TrayDaemon
