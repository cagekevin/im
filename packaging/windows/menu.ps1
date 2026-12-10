# =====================================================================
# 复盘终端 — 控制台启动菜单
# 双击 start-console.cmd 进入，数字键快捷操作。
# 本文件只做进程调度；服务逻辑（起停/健康检查/托盘）唯一归 launch-all.ps1。
# =====================================================================

$ErrorActionPreference = 'Continue'
$ScriptDir = $PSScriptRoot
$LaunchPs1 = Join-Path $ScriptDir 'launch-all.ps1'
$Root = [System.IO.Path]::GetFullPath((Join-Path $ScriptDir '..\..'))
$LogDir = Join-Path $Root 'logs'
$Port = 8765
$Url = "http://127.0.0.1:$Port/"

function Get-DaemonProcesses {
    $result = @()
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.Name -eq 'powershell.exe' -and $_.CommandLine -like '*launch-all.ps1*') { $result += $_ }
        elseif ($_.Name -eq '复盘终端.exe') { $result += $_ }
    }
    return $result
}

function Test-PortListening {
    return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

function Wait-PortReleased {
    param([int]$Seconds = 5)
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline -and (Test-PortListening)) {
        Start-Sleep -Milliseconds 200
    }
    return -not (Test-PortListening)
}

function Stop-Daemon {
    $procs = @(Get-DaemonProcesses)
    if ($procs.Count -eq 0) { Write-Host '没有运行中的守护进程。' -ForegroundColor DarkGray; return }
    foreach ($p in $procs) {
        Write-Host ("  结束 PID {0} ({1})" -f $p.ProcessId, $p.Name) -ForegroundColor DarkGray
        & taskkill.exe /PID $p.ProcessId /T /F 2>&1 | Out-Null
    }
    if (Wait-PortReleased) {
        Write-Host "守护已停止，端口 $Port 已释放。" -ForegroundColor Green
    } else {
        Write-Host "端口 $Port 仍被占用，停止未完成，请查任务管理器。" -ForegroundColor Red
    }
}

function Start-Daemon {
    $procs = @(Get-DaemonProcesses)
    if ($procs.Count -gt 0) {
        Write-Host '已有实例在运行（请先用 6 退出，或用 3 重启）。' -ForegroundColor Yellow
        return
    }
    $args = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $LaunchPs1 + '"'))
    Start-Process -FilePath 'powershell.exe' -ArgumentList $args -WorkingDirectory $ScriptDir | Out-Null
    $deadline = (Get-Date).AddSeconds(25)
    while ((Get-Date) -lt $deadline -and -not (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)) {
        Start-Sleep -Milliseconds 300
    }
    $live = @(Get-DaemonProcesses)
    if ((Test-PortListening) -and $live.Count -gt 0) {
        Write-Host "守护已启动，端口 $Port 监听中。" -ForegroundColor Green
    } else {
        Write-Host "守护未就绪（端口或进程不对），请看新开的守护窗口或 $LogDir\launcher.log。" -ForegroundColor Red
    }
}

function Show-Status {
    $conns = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if ($conns.Count -eq 0) { Write-Host "端口 $Port 未监听。" -ForegroundColor Red; return }
    Write-Host ("端口 {0} 监听中，PID: {1}" -f $Port, (($conns | ForEach-Object { $_.OwningProcess }) -join ', '))
    $procs = @(Get-DaemonProcesses)
    Write-Host ("守护进程: " + $(if ($procs.Count) { ($procs | ForEach-Object { "$($_.ProcessId) $($_.Name)" }) -join '; ' } else { '未找到' }))
    try {
        $h = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 5
        Write-Host ("health: ok={0} as_of={1} isolated={2} g3={3}" -f $h.ok, $h.today, $h.stateIsolated, $h.g3Passed) -ForegroundColor Green
    } catch {
        Write-Host ("health 读取失败: " + $_.Exception.Message) -ForegroundColor Yellow
    }
}

while ($true) {
    Write-Host ''
    Write-Host '===== 复盘终端 · 控制台 =====' -ForegroundColor Cyan
    Write-Host ' 1  启动托盘守护（用 PowerShell 启动，不用 exe）'
    Write-Host ' 2  打开观察台'
    Write-Host ' 3  重启（先停守护再启动，含服务）'
    Write-Host ' 4  查看状态'
    Write-Host ' 5  打开日志目录'
    Write-Host ' 6  退出守护并释放端口'
    Write-Host ' 0  只关闭本菜单'
    $choice = Read-Host '请输入 [0-6]'
    if ([string]::IsNullOrWhiteSpace($choice)) { return }
    switch ($choice) {
        '1' { Start-Daemon }
        '2' { Start-Process $Url }
        '3' { Stop-Daemon; Start-Daemon }
        '4' { Show-Status }
        '5' { Start-Process $LogDir }
        '6' { Stop-Daemon }
        '0' { return }
        default { Write-Host '无效输入。' -ForegroundColor Yellow }
    }
}
