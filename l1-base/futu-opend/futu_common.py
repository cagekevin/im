"""OpenD 公共逻辑：读配置、连 OpenD、检查登录态。只连不判断。

注意：futu SDK 导入时固定往 appdata/com.futunn.FutuOpenD 写日志，
本机该路径无权限。因此在 import futu 之前，先把 appdata 指向工作区可写目录。
"""
import os

# ★ 必须在 import futu 之前：重定向 SDK 日志目录，绕开系统权限问题
_HERE = os.path.dirname(os.path.abspath(__file__))
_WORKSPACE = os.path.dirname(os.path.dirname(_HERE))  # l1-base 的父 = 根
_FUTU_APPDATA = os.path.join(_WORKSPACE, ".futu-appdata")
os.makedirs(_FUTU_APPDATA, exist_ok=True)
os.environ["appdata"] = _FUTU_APPDATA

HOST = os.environ.get("FUTU_OPEND_HOST", "127.0.0.1")
PORT = int(os.environ.get("FUTU_OPEND_PORT", "11111"))
CONFIG = os.path.join(_WORKSPACE, "rules", "config", "富途标的配置.md")


def load_symbols(section="实时快照标的"):
    """从配置 Markdown 读该节下的富途标的，返回列表。不用正则。

    读配置不需要 futu，放在最前面定义，导入 futu 失败时仍可单独用。
    """
    symbols = []
    in_section = False
    with open(CONFIG, encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped.startswith("## "):
                in_section = section in stripped
                continue
            if in_section and stripped.startswith("- "):
                for token in stripped[2:].split("、"):
                    code = token.strip().split("（")[0].split("(")[0].strip()
                    # 标签后的第一个标的形如 "大盘ETF：US.SPY"，取冒号后半段
                    if "：" in code:
                        code = code.split("：", 1)[1].strip()
                    if ":" in code:
                        code = code.split(":", 1)[1].strip()
                    if code.startswith("US.") or code.startswith("HK."):
                        symbols.append(code)
    return symbols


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
