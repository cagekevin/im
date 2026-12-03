"""需求单执行器：读需求单 → 调 L1 抓数 → 调 L2 加工 → 出结果单。只调度，不判断。

用法：
  python run_request.py --file ../l3-analysis/requests/R-20261125-001.md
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
import argparse

import paths

ROOT = paths.ROOT
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
WATCHLIST = paths.watchlist_snapshot()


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
    path = paths.l3_watchlists_readme()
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
        return ["US.SPY", "US.QQQ", "US.DIA", "US.IWM"]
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
        # 分组变了就自动同步派生清单——用户加/删标的后，这里跟得上
        added, removed, changed = refresh_derived_watchlist(syms, group)
        if added:
            print("[执行器] 分组新增 %d 个，已写进抓数清单: %s" % (len(added), ",".join(added)), file=sys.stderr)
        if removed:
            print("[执行器] 分组移除 %d 个，已从抓数清单删掉: %s" % (len(removed), ",".join(removed)), file=sys.stderr)
        if changed:
            print("[执行器] 类型变化 %d 个: %s" % (len(changed),
                  "; ".join("%s %s→%s" % c for c in changed)), file=sys.stderr)
        return syms
    if name == "通信服务":
        # GICS 通信服务行业标准 ETF（见 l3-analysis/watchlists/通信服务.md）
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


def refresh_derived_watchlist(syms, group_name):
    """把「分组当前成员」同步到两个派生文件。

    分组是用户在富途里维护的，symbols.json 和 symbol_types.json 只是它的缓存。
    用户加/删标的，这里必须跟着变——否则 K线不会抓、类型查不到，
    而错误会静默传播：2026-11-26 我在富途加了 IYZ，但 symbols.json 仍是 80 个、
    symbol_types.json 里也没有它，L2 只能报"类型未知"，我还以为那是数据源的问题。

    返回 (新增, 移除, 类型变化) 三个列表，供调用方打印——不静默改。
    """
    import datetime
    truth = lookup_symbol_identity(syms)

    # ---- 1) symbols.json：REST 抓 K线用的清单，必须等于当前分组 ----
    path = paths.watchlist_snapshot()
    old_codes = []
    if os.path.exists(path):
        try:
            old_codes = [x["code"] for x in json.load(open(path, encoding="utf-8")).get("symbols", [])]
        except Exception:
            old_codes = []
    data = {"fetched_at": datetime.date.today().isoformat(), "count": len(syms),
            "symbols": [{"code": s,
                         "name": truth.get(s, {}).get("name", ""),
                         "type": truth.get(s, {}).get("stock_type", "")} for s in syms]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # ---- 2) symbol_types.json：类型注册表。合并，不删旧的 ----
    # 不删是因为别的池（如 通信服务）可能还在用不在本分组里的标的
    tpath = paths.symbol_types()
    reg = {"source": "futu_opend get_stock_basicinfo", "fetched_at": "", "types": {}}
    if os.path.exists(tpath):
        try:
            reg = json.load(open(tpath, encoding="utf-8"))
            reg.setdefault("types", {})
        except Exception:
            pass
    changed = []
    for s, v in truth.items():
        if not v.get("stock_type"):
            continue                      # 查不到就留旧值，不用空覆盖好数据
        old = reg["types"].get(s) or {}
        if old.get("stock_type") != v["stock_type"] or old.get("name") != v["name"]:
            changed.append((s, old.get("stock_type"), v["stock_type"]))
        reg["types"][s] = {"name": v.get("name", ""), "stock_type": v["stock_type"]}
    reg["fetched_at"] = datetime.date.today().isoformat()
    with open(tpath, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)

    return ([s for s in syms if s not in old_codes],
            [s for s in old_codes if s not in syms],
            changed)


def ensure_kline(symbols, days):
    """确保 REST 有这些标的的 K线。缺的写进 symbols.json 重拉。"""
    have = set()
    for sym in symbols:
        if os.path.exists(paths.l1_raw_kline(sym)):
            have.add(sym)
    missing = [s for s in symbols if s not in have]
    if not missing:
        return [], []
    # 补数据用临时清单，不覆盖全局 symbols.json（ADR-0000：别留下脏状态）
    # REST 脚本只认 symbols.json，所以：备份原文件 → 写临时清单 → 跑 → 无论成败都恢复
    backup = None
    if os.path.exists(WATCHLIST):
        backup = WATCHLIST + ".bak"
        with open(WATCHLIST, "rb") as f:
            data_bytes = f.read()
        with open(backup, "wb") as f:
            f.write(data_bytes)
    try:
        # 名字和类型必须问数据源要，不能拿代码冒充名字（ADR-0000 诚实）
        # 之前写 {"name": s, "type": "STOCK"} 把 11 个标的的 name 落成了代码、type 落成了 STOCK
        truth = lookup_symbol_identity(missing)
        data = {"fetched_at": "auto", "count": len(missing),
                "symbols": [{"code": s,
                             "name": truth.get(s, {}).get("name", ""),
                             "type": truth.get(s, {}).get("stock_type", "")} for s in missing]}
        json.dump(data, open(WATCHLIST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        script = os.path.join(ROOT, "l1-base", "futu-rest", "kline.mjs")
        r = subprocess.run(["node", script, "--period", "daily"], cwd=os.path.join(ROOT, "l1-base", "futu-rest"),
                           capture_output=True, text=True, timeout=600)
    finally:
        # 无论成功失败，恢复原清单——不留脏状态
        if backup and os.path.exists(backup):
            os.replace(backup, WATCHLIST)
    # 不靠 returncode 判断成功——验证文件是否真的落地了
    still_missing = [s for s in missing if not os.path.exists(paths.l1_raw_kline(s))]
    notes = []
    if r.returncode != 0:
        notes.append("REST进程失败:" + r.stderr[-150:])
    if still_missing:
        notes.append("补拉后仍缺:%d个(%s)" % (len(still_missing), ",".join(still_missing[:5])))

    # ★ 拉完必须重建 L1 统一产出（8字段 jsonl），否则 L2 读不到新标的。
    # 曾经漏了这步：K线文件已落地（740天、名字类型都对），但 L1 产出没更新，
    # L2 静默跳过这些标的，只输出老标的的结果——不报错，看起来像"跑成功了"。
    # 只要有新拉到的（missing 里有不在 still_missing 的），就重建；
    # 不能要求"全部成功"才重建——部分成功时已拉到的不重建，L2 照样读不到。
    newly_ok = [s for s in missing if s not in still_missing]
    if newly_ok:
        rebuild = subprocess.run(
            [PY, os.path.join(ROOT, "l1-base", "futu-rest", "adapter.py"), "kline"],
            capture_output=True, text=True, timeout=300)
        if rebuild.returncode != 0:
            notes.append("L1产出重建失败:" + (rebuild.stderr or "")[-150:])
        else:
            out_path = paths.l1_kline_jsonl()
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(rebuild.stdout)
            # 验证：新标的真的进产出文件了吗
            present = set()
            for line in open(out_path, encoding="utf-8"):
                rr = json.loads(line)
                if rr["field"] == "close":
                    present.add(rr["symbol"])
            absent = [s for s in symbols if s not in present]
            if absent:
                notes.append("L1产出重建后仍缺:%d个(%s)" % (len(absent), ",".join(absent[:5])))
    return still_missing, notes


def run_process(proc_items, req_id, symbols=None):
    """调 L2 算指标，把需求单的加工项原样传给 L2（表驱动执行）。"""
    script = os.path.join(os.path.dirname(__file__), "process.py")
    out_file = paths.l2_data(request_date(req_id), req_id)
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
        r = subprocess.run([PY, os.path.join(os.path.dirname(__file__), "check_group_fairness.py")],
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
    rpath = paths.l2_result(request_date(req.get("id", "")), req.get("id", "unknown"))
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
