<#
=====================================================================
把 tick 挂上 Windows 计划任务：每分钟叫醒一次，跑不跑由 tick 自己判断。
---------------------------------------------------------------------
对应 mac 的 packaging/mac/launchd/install.sh。

用法（在 packaging\windows\ 下，或用托盘菜单）：
  powershell -ExecutionPolicy Bypass -File .\schedule\install.ps1
  powershell -ExecutionPolicy Bypass -File .\schedule\install.ps1 -Status
  powershell -ExecutionPolicy Bypass -File .\schedule\install.ps1 -Uninstall

为什么是每 60 秒敲一次，而不是"在 10:03 排一个任务"：
  Windows 计划任务在睡眠/关机期间不补跑，排死点的任务错过了就永远不补；
  每分钟敲一次 + tick 自己看档位窗口，才扛得住"机器没开 / 睡过头"。

三个关键设置（缺一个就出问题）：
  1. S4U 登录类型 —— 不需要保存密码，任务照跑；同时不会弹出黑框。
  2. pythonw.exe   —— 无控制台窗口的 Python，避免每分钟闪一个黑框。
  3. PATH 里带 node —— tick 用 subprocess 调 kline.mjs，PATH 极简会 command not found。
=====================================================================
#>
param(
    [switch]$Uninstall,
    [switch]$Status
)

$ErrorActionPreference = "Stop"

$Here  = if ($PSScriptRoot) { $PSScriptRoot } else { $PWD.Path }
$Root  = [System.IO.Path]::GetFullPath((Join-Path $Here "..\..\.."))
$State = Join-Path $Root "l3-analysis\trading_system\state"
$TaskName = "ImReviewTick"
$TickPy = Join-Path $Root "l3-analysis\trading_system\tick.py"

# 找一个装了 fastapi/uvicorn 的 Python（与 launch-all.ps1 同一判据）
function Find-Python {
    $cands = @()
    $venv = Join-Path $Root ".venv\Scripts\python.exe"
    if (Test-Path $venv) { $cands += $venv }
    foreach ($name in @("python.exe", "python3.exe")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notlike "*WindowsApps*") { $cands += $cmd.Source }
    }
    foreach ($c in $cands) {
        if (-not (Test-Path $c)) { continue }
        try {
            $p = Start-Process -FilePath $c -ArgumentList '-c', '"import fastapi, uvicorn"' `
                -NoNewWindow -Wait -PassThru -ErrorAction Stop
            if ($p.ExitCode -eq 0) { return $c }
        } catch { }
    }
    return $null
}

function Show-Status {
    Write-Host "--- 计划任务 ---"
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($t) {
        $i = Get-ScheduledTaskInfo -TaskName $TaskName -ErrorAction SilentlyContinue
        Write-Host ("  已安装  State=" + $t.State + "  LastRun=" + $i.LastRunTime + "  LastResult=" + $i.LastTaskResult)
    } else {
        Write-Host "  （没有安装）"
    }

    Write-Host ""
    Write-Host "--- tick 开关 ---"
    $py = Find-Python
    if ($py) {
        & $py -c "import sys; sys.path.insert(0, r'$Root\l3-analysis\trading_system'); import scheduler; print(scheduler.status())"
    } else {
        Write-Host "  （找不到装了 fastapi/uvicorn 的 Python）"
    }

    Write-Host ""
    Write-Host "--- 最近日志 ---"
    $log = Join-Path $State "tick.log"
    if (Test-Path $log) { Get-Content $log -Tail 20 } else { Write-Host "  （还没有日志）" }
    exit 0
}

function Do-Uninstall {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "已卸载 $TaskName"
    exit 0
}

if ($Uninstall) { Do-Uninstall }
if ($Status)    { Show-Status }

# ── 安装 ──
$py = Find-Python
if (-not $py) {
    Write-Error "找不到装了 fastapi/uvicorn 的 Python。在项目根执行：python -m pip install fastapi uvicorn"
    exit 1
}

# pythonw.exe：无控制台窗口，避免每分钟闪黑框
$pyw = Join-Path (Split-Path $py -Parent) "pythonw.exe"
if (-not (Test-Path $pyw)) { $pyw = $py }

if (-not (Test-Path $State)) { New-Item -ItemType Directory -Force -Path $State | Out-Null }
$log = Join-Path $State "tick.log"

# PATH 里必须带 node：tick 用 subprocess 调 kline.mjs
$nodeDir = ""
$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
if ($nodeCmd) { $nodeDir = Split-Path $nodeCmd.Source -Parent }
$pathValue = (@($nodeDir, (Split-Path $py -Parent), "$env:SystemRoot\System32", $env:SystemRoot) |
    Where-Object { $_ }) -join ";"

$action = New-ScheduledTaskAction -Execute $pyw `
    -Argument "`"$TickPy`" --trigger scheduler" `
    -WorkingDirectory $Root

# 每 60 秒一次，持续无限
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 1)

# S4U：不需要保存密码，且不弹黑框
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited

$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

# 先卸再装：重复执行不会留下两个任务
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings `
    -Description "复盘系统 tick：每分钟叫醒一次，跑不跑由 tick 自己判断" | Out-Null

Write-Host "已安装 $TaskName"
Write-Host "  python: $pyw"
Write-Host "  脚本:   $TickPy"
Write-Host "  PATH:   $pathValue"
Write-Host "  日志:   $log"
Write-Host ""
Write-Host "注意：定时开关默认是**暂停**。到页面上右上角按播放才会真的跑。"
