"""原样搬自 chanlun-pro-replica src/chanlun/cl_utils.py::cl_data_to_tv_chart（commit a0f49c0）。

作用：缠论引擎对象 → 原仓库自己的图表数据形状（9 类结构 + t/c/o/h/l/v）。
**函数体一行未改**；只替换它依赖的外部模块，使其脱开原仓库的 db/exchange/chanlun 包：
  pd       = pandas
  fun      = 只提供 datetime_to_int，且为恒等（喂给引擎的 date 已经是 bar 序号 0..n-1）
  exchange = None（to_frequency=None 时不走市场频率转换分支）
改口径请对照原仓库，不要在这里改。
"""
from typing import Union, Dict, List, Tuple

import pandas as pd


class ICL(object):
    pass


class _Fun(object):
    @staticmethod
    def datetime_to_int(v):
        return v


fun = _Fun()
exchange = None


def cl_data_to_tv_chart(
    cd: ICL, config: dict, to_frequency: str = None
) -> Union[dict, None]:
    """
    将缠论数据，转换成 tv 画图的坐标数据
    """
    # K线
    klines = [
        {
            "date": k.date,
            "high": k.h,
            "low": k.l,
            "open": k.o,
            "close": k.c,
            "volume": k.a,
        }
        for k in cd.get_klines()
    ]
    klines = pd.DataFrame(klines)
    if len(klines) == 0:
        return None
    klines.loc[:, "code"] = cd.get_code()
    if to_frequency is not None:
        # 将数据转换成指定的周期数据
        market = to_frequency.split(":")[0]
        frequency = to_frequency.split(":")[1]
        if market == "a":
            klines = exchange.convert_stock_kline_frequency(klines, frequency)
        elif market == "futures":
            klines = exchange.convert_futures_kline_frequency(klines, frequency)
        elif market == "currency":
            klines = exchange.convert_currency_kline_frequency(klines, frequency)
        else:
            raise Exception(f"图表周期数据转换，不支持的市场 {market}")

    # K 线数据
    kline_ts = klines["date"].map(fun.datetime_to_int).tolist()
    kline_cs = klines["close"].tolist()
    kline_os = klines["open"].tolist()
    kline_hs = klines["high"].tolist()
    kline_ls = klines["low"].tolist()
    kline_vs = klines["volume"].tolist()

    fx_data = []
    if config["chart_show_fx"] == "1":
        for fx in cd.get_fxs():
            fx_data.append(
                {
                    "points": [
                        {"time": fun.datetime_to_int(fx.k.date), "price": fx.val},
                        {"time": fun.datetime_to_int(fx.k.date), "price": fx.val},
                    ],
                    "text": fx.type,
                }
            )

    bi_chart_data = []
    if config["chart_show_bi"] == "1":
        for bi in cd.get_bis():
            bi_chart_data.append(
                {
                    "points": [
                        {
                            "time": fun.datetime_to_int(bi.start.k.date),
                            "price": bi.start.val,
                        },
                        {
                            "time": fun.datetime_to_int(bi.end.k.date),
                            "price": bi.end.val,
                        },
                    ],
                    "linestyle": "0" if bi.is_done() else "1",
                }
            )

    xd_chart_data = []
    if config["chart_show_xd"] == "1":
        for xd in cd.get_xds():
            xd_chart_data.append(
                {
                    "points": [
                        {
                            "time": fun.datetime_to_int(xd.start.k.date),
                            "price": xd.start.val,
                        },
                        {
                            "time": fun.datetime_to_int(xd.end.k.date),
                            "price": xd.end.val,
                        },
                    ],
                    "linestyle": "0" if xd.is_done() else "1",
                }
            )

    zsd_chart_data = []
    if config["chart_show_zsd"] == "1":
        for zsd in cd.get_zsds():
            zsd_chart_data.append(
                {
                    "points": [
                        {
                            "time": fun.datetime_to_int(zsd.start.k.date),
                            "price": zsd.start.val,
                        },
                        {
                            "time": fun.datetime_to_int(zsd.end.k.date),
                            "price": zsd.end.val,
                        },
                    ],
                    "linestyle": "0" if zsd.is_done() else "1",
                }
            )

    bi_zs_chart_data = []
    if config["chart_show_bi_zs"] == "1":
        for zs_type in config["zs_bi_type"]:
            for zs in cd.get_bi_zss(zs_type):
                bi_zs_chart_data.append(
                    {
                        "points": [
                            {
                                "time": fun.datetime_to_int(zs.start.k.date),
                                "price": zs.zg,
                            },
                            {
                                "time": fun.datetime_to_int(zs.end.k.date),
                                "price": zs.zd,
                            },
                        ],
                        "linestyle": "0" if zs.done else "1",
                    }
                )

    xd_zs_chart_data = []
    if config["chart_show_xd_zs"] == "1":
        for zs_type in config["zs_xd_type"]:
            for zs in cd.get_xd_zss(zs_type):
                xd_zs_chart_data.append(
                    {
                        "points": [
                            {
                                "time": fun.datetime_to_int(zs.start.k.date),
                                "price": zs.zg,
                            },
                            {
                                "time": fun.datetime_to_int(zs.end.k.date),
                                "price": zs.zd,
                            },
                        ],
                        "linestyle": "0" if zs.done else "1",
                    }
                )

    zsd_zs_chart_data = []
    if config["chart_show_zsd_zs"] == "1":
        for zs in cd.get_zsd_zss():
            zsd_zs_chart_data.append(
                {
                    "points": [
                        {"time": fun.datetime_to_int(zs.start.k.date), "price": zs.zg},
                        {"time": fun.datetime_to_int(zs.end.k.date), "price": zs.zd},
                    ],
                    "linestyle": "0" if zs.done else "1",
                }
            )

    # 背驰信息
    bc_infos = {}
    # 买卖点信息
    mmd_infos = {}

    lines = {
        "bi": cd.get_bis(),
        "xd": cd.get_xds(),
        "zsd": cd.get_zsds(),
    }
    line_type_map = {"bi": "笔", "xd": "段", "zsd": "走", "qsd": "趋"}
    bc_type_map = {
        "bi": "BI",
        "xd": "XD",
        "zsd": "ZSD",
        "qsd": "QSD",
        "pz": "PZ",
        "qs": "QS",
    }
    mmd_type_map = {
        "1buy": "1B",
        "2buy": "2B",
        "l2buy": "L2B",
        "3buy": "3B",
        "l3buy": "L3B",
        "1sell": "1S",
        "2sell": "2S",
        "l2sell": "L2S",
        "3sell": "3S",
        "l3sell": "L3S",
    }
    for line_type, ls in lines.items():
        for l in ls:
            bcs = l.line_bcs("|")
            if len(bcs) != 0 and l.end.k.date not in bc_infos.keys():
                bc_infos[l.end.k.date] = {
                    "price": l.end.val,
                    "bc_infos": {_type: [] for _type in line_type_map.keys()},
                }
            if config[f"chart_show_{line_type}_bc"] == "1":
                for bc in bcs:
                    bc_infos[l.end.k.date]["bc_infos"][line_type].append(
                        bc_type_map[bc]
                    )

            mmds = l.line_mmds("|")
            if len(mmds) != 0 and l.end.k.date not in mmd_infos.keys():
                mmd_infos[l.end.k.date] = {
                    "price": l.end.val,
                    "mmd_infos": {_type: [] for _type in line_type_map.keys()},
                }
            if config[f"chart_show_{line_type}_mmd"] == "1":
                for mmd in mmds:
                    mmd_infos[l.end.k.date]["mmd_infos"][line_type].append(
                        mmd_type_map[mmd]
                    )

    bc_chart_data = []
    for dt, bc in bc_infos.items():
        bc_text = "/".join(
            [
                f"{line_type_map[_type]}:{','.join(list(set(_bcs)))}"
                for _type, _bcs in bc["bc_infos"].items()
                if len(_bcs) > 0
            ]
        )
        if len(bc_text) > 0:
            bc_chart_data.append(
                {
                    "points": {"time": fun.datetime_to_int(dt), "price": bc["price"]},
                    "text": bc_text,
                }
            )

    mmd_chart_data = []
    for dt, mmd in mmd_infos.items():
        mmd_text = "/".join(
            [
                f"{line_type_map[_type]}:{','.join(list(set(_mmds)))}"
                for _type, _mmds in mmd["mmd_infos"].items()
                if len(_mmds) > 0
            ]
        )
        if len(mmd_text) > 0:
            mmd_chart_data.append(
                {
                    "points": {"time": fun.datetime_to_int(dt), "price": mmd["price"]},
                    "text": mmd_text,
                }
            )

    fx_data.sort(key=lambda v: v["points"][0]["time"], reverse=False)
    bi_chart_data.sort(key=lambda v: v["points"][0]["time"], reverse=False)
    xd_chart_data.sort(key=lambda v: v["points"][0]["time"], reverse=False)
    zsd_chart_data.sort(key=lambda v: v["points"][0]["time"], reverse=False)
    bi_zs_chart_data.sort(key=lambda v: v["points"][0]["time"], reverse=False)
    xd_zs_chart_data.sort(key=lambda v: v["points"][0]["time"], reverse=False)
    zsd_zs_chart_data.sort(key=lambda v: v["points"][0]["time"], reverse=False)
    bc_chart_data.sort(key=lambda v: v["points"]["time"], reverse=False)
    mmd_chart_data.sort(key=lambda v: v["points"]["time"], reverse=False)

    return {
        "t": kline_ts,
        "c": kline_cs,
        "o": kline_os,
        "h": kline_hs,
        "l": kline_ls,
        "v": kline_vs,
        "fxs": fx_data,
        "bis": bi_chart_data,
        "xds": xd_chart_data,
        "zsds": zsd_chart_data,
        "bi_zss": bi_zs_chart_data,
        "xd_zss": xd_zs_chart_data,
        "zsd_zss": zsd_zs_chart_data,
        "bcs": bc_chart_data,
        "mmds": mmd_chart_data,
    }
