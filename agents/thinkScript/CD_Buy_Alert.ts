# =============================================================================
# CD Buy Alert — 严格复刻 l2-compute/indicators.py::cd_signals
# 段落状态机版，已用 70 万根 K 线逐根验证与 Python 零差异（见 HANDOFF.md）
#
# 重要：本脚本只算 CD buy + 轮次计数，"趋势过滤"不在脚本里算。
#   趋势在/不在由仓库 agents/scripts/tos_watchlist.py 算好，导出成 watchlist；
#   只对"趋势在列表"里的票挂本 alert，等价于"趋势在 AND CD buy"。
#   理由：跨周期 5ATR pivot 状态机在 thinkScript 无法编译验证，故把趋势判断
#   留在仓库（L2 owner 已验证），TOS 侧只保留可严格验证的 CD buy 部分。
#
# 计数：本脚本挂在一张图表上，每出一次 CD buy 计数 +1 提醒"本轮第 N 次"。
#   "本轮结束"= 票从趋势 watchlist 移除 -> 重新导入后计数从 1 重新开始。
#
# 防未来函数：所有信号基于 close[1]（已收盘 K 线），当前 bar 只做提醒。
# =============================================================================

input alertOn = {default "ON", "OFF"};

# ---------------------------------------------------------------------------
# EMA 严格复刻 Python ema()（首值=第一个有效样本，k=2/(n+1)）
# 不用内置 ExpAverage（种子不同），自己递推；IsNaN 守卫防首根污染
# ---------------------------------------------------------------------------
script pyEMA {
    input data = close;
    input length = 12;
    def k = 2.0 / (length + 1);
    def out;
    if IsNaN(out[1]) {
        out = if IsNaN(data) then Double.NaN else data;
    } else {
        out = if IsNaN(data) then out[1] else data * k + out[1] * (1 - k);
    }
    plot EMA = out;
}

# ---------------------------------------------------------------------------
# CD buy 严格等价状态机（输入用 close[1]/high[1]/low[1]，已收盘口径）
# 逐行对应 cd_signals(): D/A/M -> cond -> 段落滚动 -> AAA/BBB/CCC/JJJ/buy
# ---------------------------------------------------------------------------
def c = close[1];

def D = pyEMA(c, 12) - pyEMA(c, 26);
def A = pyEMA(D, 9);
def M = (D - A) * 2;
def Mprev = M[1];
def Dprev = D[1];

def condDC = Mprev >= 0 and M < 0;   # 死叉：进入下跌段
def condGC = Mprev <= 0 and M > 0;   # 金叉：进入上涨段

# 当前段低/高及对应 DIF（死叉重置低、金叉重置高）
def curLow = if BarNumber() == 1 then c
             else if condDC then c else Min(curLow[1], c);
def curDIFL = if BarNumber() == 1 then D
              else if condDC then D else Min(curDIFL[1], D);
def curHigh = if BarNumber() == 1 then c
              else if condGC then c else Max(curHigh[1], c);
def curDIFH = if BarNumber() == 1 then D
              else if condGC then D else Max(curDIFH[1], D);

# 上一段 / 上上段（金叉冻结低、死叉冻结高）
def prevLow = if BarNumber() == 1 then Double.NaN
              else if condGC then curLow[1] else prevLow[1];
def prevDIFL = if BarNumber() == 1 then Double.NaN
               else if condGC then curDIFL[1] else prevDIFL[1];
def prev2Low = if BarNumber() == 1 then Double.NaN
               else if condGC then prevLow[1] else prev2Low[1];
def prev2DIFL = if BarNumber() == 1 then Double.NaN
                else if condGC then prevDIFL[1] else prev2DIFL[1];

def prevHigh = if BarNumber() == 1 then Double.NaN
               else if condDC then curHigh[1] else prevHigh[1];
def prevDIFH = if BarNumber() == 1 then Double.NaN
               else if condDC then curDIFH[1] else prevDIFH[1];
def prev2High = if BarNumber() == 1 then Double.NaN
                else if condDC then prevHigh[1] else prev2High[1];
def prev2DIFH = if BarNumber() == 1 then Double.NaN
                else if condDC then prevDIFH[1] else prev2DIFH[1];

def okA = !IsNaN(prevLow) and !IsNaN(prevDIFL) and !IsNaN(Mprev);
def AAA = okA and curLow < prevLow and curDIFL > prevDIFL and Mprev < 0 and D < 0;
def okB = !IsNaN(prev2Low) and !IsNaN(prevDIFL) and !IsNaN(prev2DIFL) and !IsNaN(Mprev);
def BBB = okB and curLow < prev2Low and curDIFL < prevDIFL
          and curDIFL > prev2DIFL and Mprev < 0 and D < 0;
def CCC = (AAA or BBB) and D < 0;
def CCCprev = if BarNumber() == 1 then 0 else CCC[1];
def JJJ = CCCprev and !IsNaN(Dprev) and AbsValue(Dprev) >= AbsValue(D) * 1.01;
def JJJprev = if BarNumber() == 1 then 0 else JJJ[1];
def cdBuy = (not JJJprev) and JJJ;

# ---------------------------------------------------------------------------
# 本轮计数：每次 CD buy +1。趋势破坏由 watchlist 移除处理，不在脚本内重置。
# ---------------------------------------------------------------------------
def counter = if BarNumber() == 1 then 0
              else if cdBuy then counter[1] + 1
              else counter[1];

# ---------------------------------------------------------------------------
# 提醒与显示
# ---------------------------------------------------------------------------
def sigBar = !IsNaN(close[1]);
def fire = sigBar and cdBuy;
Alert(alertOn == "ON" and fire,
      "CD Buy 本轮第 " + counter + " 次 (" + GetSymbol() + ")",
      Alert.BAR, Sound.Ding);

AddLabel(yes,
         "CD 本轮第 " + counter + " 次  CDbuy:" + (if cdBuy then "YES" else "-"),
         if cdBuy then Color.CYAN else Color.GRAY);

plot CDbuy = cdBuy;
CDbuy.SetPaintingStrategy(PaintingStrategy.BOOLEAN_ARROW_UP);
CDbuy.SetDefaultColor(Color.CYAN);
