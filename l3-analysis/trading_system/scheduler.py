"""定时开关：前端右上角那个播放 / 暂停按钮的状态。

为什么是**文件**而不是进程信号（2026-12-06 用户定）：
定时器（launchd / cron）每分钟起一个进程，它不常驻、也没有"暂停"这个动作。
要让暂停生效，只能让每次醒来的 tick 先读一个落盘状态——
状态在内存里的话，重启网页就丢了；在进程里的话，根本没有那个进程。

口径（三条，都不许改）：

1. **文件不存在 = 暂停。** 用户的原话是"我播放之后，这个定时才会开启"。
   默认开启等于"没点过也开始自动交易"，方向反了。
   读不出来（坏 JSON / 权限）也按暂停处理——宁可不动，不可乱开。

2. **这个开关只管"定时要不要敲门"，不管"敲了之后判不判"。**
   该不该判由档位和 PRD 4.5（信号下一根就过期）决定。
   一旦让开关参与判定，"暂停"就变成了绕过信号过期规则的后门。

3. **手动点"抓数据 / 计算"不受它影响。** 那是人的动作，不是定时。
   暂停定时不等于冻结系统，人想跑随时能跑。

唯一的读者是 `tick`（P2）和页面的状态显示。别的地方不许读它来做别的判断——
多一个读者，就多一个"暂停为什么不生效"的排查方向。
"""
import json
import os

import _boot_trading  # noqa: E402,F401  sys.path 只在这里设一次

import filelock
import paths_l3 as paths
import timeutil


def _read():
    """读开关文件。返回 dict 或 None（不存在 / 坏了 / 形状不对）。"""
    path = paths.scheduler_path()
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("enabled"), bool):
        return None
    return doc


def is_enabled():
    """定时能不能跑。**唯一该被 tick 调用的入口。**"""
    doc = _read()
    return bool(doc and doc["enabled"])


def status():
    """给页面看的状态。坏了照实说"暂停"，不编 changedAt。"""
    doc = _read()
    return {"enabled": bool(doc and doc["enabled"]),
            "changedAt": (doc or {}).get("changedAt")}


def set_enabled(enabled):
    """切开关。只接受 bool——别把 "false" 字符串当成关。"""
    if not isinstance(enabled, bool):
        raise TypeError("enabled 必须是 bool，收到 %r" % (enabled,))

    path = paths.scheduler_path()
    doc = {"enabled": enabled, "changedAt": timeutil.now_iso()}
    tmp = path + ".tmp"

    # 锁 + 临时文件 + 原子替换：读到一半被截断的 JSON 会被 _read 当成"暂停"，
    # 那会让正在跑的定时突然停——写的人只有网页，但不能赌它不会被打断。
    with filelock.exclusive(path + ".lock"):
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    return status()
