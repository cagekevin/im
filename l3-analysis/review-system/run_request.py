"""需求单执行器：读需求单 → 调 L1 抓数 → 调 L2 加工 → 出结果单。只调度，不判断。

用法：
  python run_request.py --file 2026-11-25/需求单_R-20261125-001.md
  python run_request.py --file ... --dry    # 只解析不执行

职责边界：
- 解析需求单（标的集/数据项/加工项）
- 标的集：futu:ETF组 → 调 OpenD 拉分组；shepherd:核心 → 读 watchlists
- 数据项：K线N日 → 确保 REST 有数据；实时快照 → 待接
- 加工项：调 process.py 算指标
- 出结果单（满足/部分满足/失败 + 缺口）
判断（谁强谁弱）归 L3，这里只保证"数据齐、指标算出来"。
"""
import sys
import os
import json
import subprocess
import tempfile
import argparse

_HERE = os.path.dirname(os.path.abspath(__file__))
# review-system 是复盘线 L3：需求单执行器（触发 L1/L2）。L2 在 l2-processing/。
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "l2-processing")))

import constants
import l2_in
import l2_out
import paths
import paths_review

ROOT = paths.ROOT
PY = sys.executable   # 用当前解释器，不用写死的 .venv/Scripts/python.exe（Windows 路径，macOS 上不存在）
# process.py 和 check_group_fairness.py 都是本线 L3（同目录）：
# 它们要读意图（symbols / symbol_types / 加工项），而意图归 L3。
PROCESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "process.py")
L3_FAIRNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_group_fairness.py")


def request_date(req_id):
    """从需求单 ID 取日期：'R-20261125-007' → '2026-11-25'。
    ID 格式是 R-YYYYMMDD-序号，日期就在里面，不用另传。格式不对就报错，不猜。"""
    parts = req_id.split("-")
    if len(parts) != 3 or parts[0] != "R" or len(parts[1]) != 8 or not parts[1].isdigit():
        raise ValueError("需求单 ID 必须是 R-YYYYMMDD-序号 格式，收到: %r" % req_id)
    d = parts[1]
    return "%s-%s-%s" % (d[:4], d[4:6], d[6:])


def parse_request(path):
    """解析需求单的 yaml 块。朴素逐行解析，不用正则。"""
    req = {}
    in_yaml = False
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("```yaml"):
                in_yaml = True
                continue
            if s.startswith("```") and in_yaml:
                break
            if in_yaml and ":" in s and not s.startswith("#"):
                k, v = s.split(":", 1)
                req[k.strip()] = v.strip()
    return req


def parse_list(val):
    """'[A, B, C]' → ['A','B','C']"""
    v = val.strip()
    if v.startswith("[") and v.endswith("]"):
        v = v[1:-1]
    return [x.strip() for x in v.split(",") if x.strip()]


def load_group_map():
    """从 watchlists 注册表读 futu:xxx → OpenD 组名。不靠字符串裁剪（那是硬编码）。"""
    path = paths_review.watchlists_readme()
    out = {}
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        s = line.strip()
        # 形如: | `futu:ETF组` | ... | OpenD `get_user_security("ETF")` | ...
        if s.startswith("| `futu:") and "get_user_security(" in s:
            cells = [c.strip() for c in s.strip("|").split("|")]
            key = cells[0].strip("` ")
            cell = [c for c in cells if "get_user_security(" in c][0]
            start = cell.find('get_user_security("') + len('get_user_security("')
            end = cell.find('")', start)
            out[key] = cell[start:end]
    return out


def resolve_symbol_set(name):
    """标的集 → 代码列表。支持 "A + B" 合并。"""
    if "+" in name:
        out = []
        for part in name.split("+"):
            out += resolve_symbol_set(part.strip())
        # 去重保序
        seen, uniq = set(), []
        for x in out:
            if x not in seen:
                seen.add(x)
                uniq.append(x)
        return uniq
    if name.startswith("大盘"):
        return list(constants.INDICES)
    if name.startswith("跨资产"):
        return ["US.GLD", "US.TLT", "US.HYG", "US.VXX"]
    """标的集 → 代码列表。"""
    if name.startswith("futu:"):
        group = load_group_map().get(name)
        if not group:
            return []
        # 调 OpenD 拉分组
        code = (
            "import sys; sys.path.insert(0, r'%s');\n"
            "import futu_common\n"
            "ctx=futu_common.connect()\n"
            "try:\n"
            "    ret,d=ctx.get_user_security('%s')\n"
            "    print('\\n'.join([r['code'] for _,r in d.iterrows() if str(r['code']).startswith('US.')]))\n"
            "finally: ctx.close()\n" % (os.path.join(ROOT, "l1-base", "futu-opend"), group)
        )
        out = subprocess.run([PY, "-c", code], capture_output=True, text=True, timeout=60)
        syms = [x for x in out.stdout.strip().split("\n") if x.startswith("US.")]
        # 不靠"有输出"判断成功：进程失败或拉回空列表都要显性报错
        if out.returncode != 0:
            raise RuntimeError("OpenD 拉分组失败: " + out.stderr[-200:])
        if not syms:
            raise RuntimeError("OpenD 返回空分组（组名=%s），不是空组就是接口异常" % group)
        # 只返回成员，不写任何清单。
        # 同步清单是交易线自己的事（它的 symbols.json 归它维护）；
        # 复盘线要算哪些票由需求单决定，算完就完，不留下状态。
        return syms
    if name == "通信服务":
        # GICS 通信服务行业标准 ETF（见 l3-analysis/review-system/config/watchlists/通信服务.md）
        # 只放行业级 ETF，不放个股、不放细分主题
        return ["US.XLC", "US.VOX", "US.IYZ", "US.FCOM"]
    if name == "shepherd:核心":
        return ["US.SPY", "US.QQQ", "US.DIA", "US.SOXX", "US.SMH",
                "US.XLE", "US.XLF", "US.GLD", "US.HYG", "US.TLT"]
    return parse_list(name)


def lookup_symbol_identity(codes):
    """问 OpenD 要真实名字和类型。查不到就留空——不用代码冒充名字（ADR-0000）。"""
    if not codes:
        return {}
    sys.path.insert(0, os.path.join(ROOT, "l1-base", "futu-opend"))
    os.environ.setdefault("appdata", os.path.join(ROOT, "data", ".appdata"))
    import futu_common
    ctx = futu_common.connect()
    out = {}
    try:
        for i in range(0, len(codes), 20):
            ret, d = ctx.get_stock_basicinfo(market="US", code_list=codes[i:i+20])
            if ret != 0:
                raise RuntimeError("get_stock_basicinfo 失败: %s" % ret)
            for _, row in d.iterrows():
                out[row["code"]] = {"name": row["name"], "stock_type": row["stock_type"]}
    finally:
        ctx.close()
    missing_truth = [c for c in codes if c not in out]
    if missing_truth:
        print("[执行器] 警告：查不到真实身份 %s，name/type 将留空" % ",".join(missing_truth), file=sys.stderr)
    return out


def ensure_kline(symbols, days):
    """确保 L1 有这些标的的 K 线。缺的拉一次。

    **不碰交易线的任何文件**（2026-12-05 改）。
    以前这里写交易线的 symbols.json（备份 → 覆盖 → 恢复），
    等于复盘线在改交易线的意图——两条线因此绑死，而且失败时会把交易线清单留在脏状态。
    现在给 kline.mjs 传一个**临时清单文件**（--list），跑完删掉。
    复盘线的池子归复盘线，交易线的清单归交易线，互不写。
    """
    have = set()
    for sym in symbols:
        if l2_in.kline_exists(sym, "daily"):
            have.add(sym)
    missing = [s for s in symbols if s not in have]
    if not missing:
        return [], []

    # 名字和类型必须问数据源要，不能拿代码冒充名字（ADR-0000 诚实）
    truth = lookup_symbol_identity(missing)
    data = {"fetched_at": "auto", "count": len(missing),
            "symbols": [{"code": s,
                         "name": truth.get(s, {}).get("name", ""),
                         "type": truth.get(s, {}).get("stock_type", "")} for s in missing]}

    script = os.path.join(ROOT, "l1-base", "futu-rest", "kline.mjs")
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False,
                                      encoding="utf-8")
    try:
        json.dump(data, tmp, ensure_ascii=False)
        tmp.close()
        r = subprocess.run(
            ["node", script, "--period", "daily", "--list", tmp.name],
            cwd=os.path.join(ROOT, "l1-base", "futu-rest"),
            capture_output=True, text=True, timeout=600)
    finally:
        # 临时文件用完就删。它不是任何一方的清单，只是这次调用的参数。
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    # 不靠 returncode 判断成功——验证文件是否真的落地了
    still_missing = [s for s in missing if not l2_in.kline_exists(s, "daily")]
    notes = []
    if r.returncode != 0:
        notes.append("REST进程失败:" + r.stderr[-150:])
    if still_missing:
        notes.append("补拉后仍缺:%d个(%s)" % (len(still_missing), ",".join(still_missing[:5])))

    # ⚠️ 2026-12-04 删除"重建 8 字段 jsonl"这一步。
    # 那条产物线只有 adapter.py 会写，而 L2 已直接读 l1-base/data/kline/{level}（scan.load_bars）。
    # 源只有一个，就不要再生产第二份。原来的教训（漏了这步导致 L2 静默跳过）
    # 由"scan.load_bars 读不到就返回 gap"接管，不会再静默。
    return still_missing, notes


def run_process(proc_items, req_id, symbols=None):
    """调 L2 算指标，把需求单的加工项原样传给 L2（表驱动执行）。"""
    script = PROCESS
    out_file = l2_out.review_data_path(request_date(req_id), req_id)
    items = ",".join(proc_items)
    # 横截面 250 日指标要 251 个交易日才够算（涨幅需要 N+1 个点）
    days = "260" if "池内" in items else "250"
    cmd = [PY, script, "--request", req_id, "--days", days, "--items", items]
    if symbols:
        cmd += ["--symbols", ",".join(symbols)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return None, "L2失败:" + r.stderr[-200:]
    # ★ 把 L2 的 stdout 真正写进结果文件（之前漏了这步，返回的是假路径）
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(r.stdout)
    return out_file, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    req = parse_request(args.file)
    print("[执行器] 解析需求单:", req.get("id"), "|", req.get("目的"), file=sys.stderr)

    symbols = resolve_symbol_set(req.get("标的集", ""))
    print("[执行器] 标的集解析:", len(symbols), "个", file=sys.stderr)

    # 标的集来自富途分组时，顺带核查分组本身公不公平（只出事实，不阻断执行）
    # 池子歪了，池内百分位就全是假的——所以每次用到分组都核一遍，不靠人记得跑
    group_notes = []
    if req.get("标的集", "").startswith("futu:"):
        r = subprocess.run([PY, L3_FAIRNESS],
                           capture_output=True, text=True, timeout=120)
        group_notes = [l for l in (r.stdout or "").split("\n") if l.strip()]
        if r.returncode != 0:
            print("[执行器] 分组公平性核查发现偏差（不阻断）：", file=sys.stderr)
            for l in group_notes:
                if l.strip().startswith(("  ", "发现", "ETF ")):
                    print("  " + l.strip(), file=sys.stderr)
    if args.dry:
        print(json.dumps({"id": req.get("id"), "symbols": len(symbols),
                          "data": req.get("数据项"), "proc": req.get("加工项")}, ensure_ascii=False))
        return

    gaps = []
    # 数据项：K线N日
    data_items = parse_list(req.get("数据项", ""))
    for item in data_items:
        if item.startswith("K线"):
            missing, notes = ensure_kline(symbols, 250)
            if missing or notes:
                print("[执行器] K线补齐:", len(missing), "个待补", file=sys.stderr)
            gaps += ["K线:" + n for n in notes if n]

    # 加工项（池内百分位是横截面指标，由 L2 全池一起算，执行器只传标的列表）
    out_file, err = run_process(parse_list(req.get("加工项", "")), req.get("id"), symbols)

    # 统计输出（按 ADR-0005：只认结果层——文件存在且真有内容才算成）
    count = 0
    if out_file and os.path.exists(out_file):
        count = sum(1 for _ in open(out_file, encoding="utf-8"))

    # 判定：失败就是失败，不粉饰、不继续
    failure_reasons = []
    if err:
        failure_reasons.append(err)
    if count == 0:
        failure_reasons.append("L2 输出为空（0 行）——进程返回 0 但没产出")

    if failure_reasons:
        status = "失败"
        gaps += failure_reasons
    else:
        status = "部分满足" if gaps else "满足"

    result = {"id": req.get("id"), "状态": status, "标的数": len(symbols),
              "加工项": req.get("加工项", ""),
              "加工结果": out_file if out_file and count else "",
              "记录数": count, "缺口": gaps,
              "失败原因": failure_reasons}
    print(json.dumps(result, ensure_ascii=False, indent=2))

    # 结果单落盘
    # 结果单是 L2 给 L3 的答复，属于 L2 的产物，不放 L3 的 requests 目录
    rpath = l2_out.review_result_path(request_date(req.get("id", "")), req.get("id", "unknown"))
    with open(rpath, "w", encoding="utf-8") as f:
        f.write("# 结果单 " + req.get("id", "") + "\n\n```yaml\n")
        for k, v in result.items():
            f.write("%s: %s\n" % (k, v))
        f.write("```\n")
        if failure_reasons:
            f.write("\n> ⛔ **本单失败**。L3 需要决定：换数据源？换标的？还是放弃这次观察？\n")
            f.write("> 下层不替 L3 决定，失败原样上报。\n")
    print("[执行器] 结果单:", rpath, file=sys.stderr)

    # 失败必须以非 0 退出码结束——让 L3/调用方无法把"失败"当成"跑完了"
    if failure_reasons:
        print("[执行器] ⛔ 需求单失败，退出码 1。L3 需决定下一步。", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
