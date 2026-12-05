"""OpenD 公共逻辑：读配置、连 OpenD、检查登录态。只连不判断。

注意：futu SDK 导入时固定往 appdata/com.futunn.FutuOpenD 写日志，
本机该路径无权限。因此在 import futu 之前，先把 appdata 指向工作区可写目录。
"""
import json
import os

# ★ 必须在 import futu 之前：重定向 SDK 日志目录，绕开系统权限问题
_HERE = os.path.dirname(os.path.abspath(__file__))
_WORKSPACE = os.path.dirname(os.path.dirname(_HERE))  # l1-base 的父 = 根
_FUTU_APPDATA = os.path.join(_WORKSPACE, ".futu-appdata")
os.makedirs(_FUTU_APPDATA, exist_ok=True)
os.environ["appdata"] = _FUTU_APPDATA

HOST = os.environ.get("FUTU_OPEND_HOST", "127.0.0.1")
PORT = int(os.environ.get("FUTU_OPEND_PORT", "11111"))
# **数据在 JSON，说明在 Markdown。**
# 2026-12-05 之前这里拿 Markdown 当数据库：靠 "## 实时快照标的" 定位、
# 按 "、" 切、靠 startswith("US.") 认标的。标题改一个字就静默返回空列表。
CONFIG = os.path.join(_HERE, "config.json")


def load_symbols(section="实时快照标的"):
    """某个节下的富途标的。节不存在 → 空列表，不抛。

    读配置不需要 futu，放在最前面定义，导入 futu 失败时仍可单独用。
    """
    with open(CONFIG, encoding="utf-8") as f:
        doc = json.load(f)
    return list((doc.get("symbols") or {}).get(section) or [])


# futu 导入放在配置函数之后；失败时给出清晰缺口信息
try:
    from futu import OpenQuoteContext, RET_OK
    # 压掉 SDK 打到 stdout 的连接日志（否则污染 JSON Lines 输出）
    import logging
    from futu.common.ft_logger import FTLog
    _logger = FTLog()
    _logger.console_logger.setLevel(logging.CRITICAL)
    _FUTU_OK = True
except Exception as e:
    _FUTU_OK = False
    _FUTU_ERR = str(e)


def connect():
    """返回已连接的 ctx；调用方负责 close。"""
    if not _FUTU_OK:
        raise RuntimeError("futu SDK 不可用: " + _FUTU_ERR)
    return OpenQuoteContext(host=HOST, port=PORT)


def check_login(ctx):
    """返回 (行情登录, 交易登录, 原始信息)。不做判断，只取状态。"""
    ret, data = ctx.get_global_state()
    if ret == RET_OK:
        return data.get("qot_logined"), data.get("trd_logined"), dict(data)
    return None, None, {"error": str(data)}
