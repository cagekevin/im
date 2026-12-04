# 交接：蓝黄梯子观察系统 · mockup → 正式项目

> 给写代码的模型看：照这份把设计稿做成真系统。
> **先读 `../PRD.md`**——那是产品规格书，本文只讲"怎么落地"。

## 一、先搞清楚两件事

### 1.1 这不是一个"照着截图还原"的项目

**设计稿里的数字全部来自真实数据**，不是设计稿定的。
- 大盘四指数的价格、梯子、破位数 → 来自 L1/L2 实时计算
- 观察列表 → 来自事件流推导
- 概念共振 → 来自 concepts.json + L2

**做的时候不能硬编码任何数字。** 每个数字都要能追溯到数据源。

### 1.2 mockup 目录里两个 HTML 的关系

| 文件 | 是什么 | 用途 |
|---|---|---|
| `gemini-v1.html` | **模板**（`window.__DATA__ = null`，等数据填充） | 改这个 |
| `index.html` | **生成产物**（数据已内联，可直接双击打开） | 只用来对照效果 |

**`index.html` 由 `l2-processing/build_site_data.py` 生成，不要手改。**
改界面改 `gemini-v1.html`，然后重跑生成器。

## 二、目标项目

- **位置**：`d:\.dsh\im\server\`
- **框架**：FastAPI（后端）+ 原生 HTML/JS（前端）
- **为什么不用 React/Vue**：PRD 5.1 已定——前端只是薄薄一层展示，不需要构建步骤。**如果以后前端复杂到需要组件化，再迁移。**

## 三、目录结构

```
server/
├── main.py                 FastAPI 入口
├── api/
│   ├── __init__.py
│   ├── daily.py            GET  /api/daily          今日观察
│   ├── stock.py            GET  /api/stock/{sym}    单标的序列（现算）
│   ├── watchlist.py        GET/POST /api/watchlist  观察列表读写
│   └── events.py           POST /api/events         写事件
├── static/
│   ├── index.html          从 mockup/gemini-v1.html 改造
│   ├── app.js              渲染逻辑
│   └── vendor/tailwind.js  从 mockup/vendor 拷过来
└── requirements.txt
```

## 四、前端改造清单（从 gemini-v1.html 出发）

### 4.1 必须改的

| 项 | 现在 | 改成 |
|---|---|---|
| 数据来源 | `window.__DATA__` 内联 | `fetch('/api/daily')` |
| 观察列表移除 | 直接删数组 | `POST /api/watchlist {action:'remove'}` |
| 模拟开仓 | 改本地数组 | `POST /api/events {type:'open'}` |
| 标的下拉 | 只有 3 个假选项 | `GET /api/stock/list` 返回全量 |
| 详情页 K 线图 | `buildMockLadderSvg` 编的曲线 | `GET /api/stock/{sym}?level=daily` 拿真序列画 |

### 4.2 保留不动的

- 顶部约束条（文案已经是真实的）
- 大盘卡片布局 + 迷你梯子 SVG（`miniLadderSVG` 函数可以留，改数据来源）
- 观察列表表格结构
- 概念共振表结构
- 账本表结构
- Tailwind 类名

### 4.3 要删的

| 删什么 | 为什么 |
|---|---|
| `buildMockLadderSvg` | 用 sin/cos 编的假曲线，不是真数据 |
| "连续共振示例 · SPY（3级）" 那条 | 硬编码的假示例 |
| `state.watchlist` 里的假数据（QQQ/SPY/IONQ/GDX） | 真实数据从 API 来 |

## 五、后端实现要点

### 5.1 唯一公式来源

```python
import sys
sys.path.insert(0, os.path.join(ROOT, "l2-processing"))
import indicators   # 梯子和 CD 的唯一实现
import events       # 事件推导的唯一实现
```

**绝对不许在 server 里重写一遍梯子或 CD 公式。**（ADR-0004）

### 5.2 API 设计

**`GET /api/daily`**
```json
{
  "date": "2026-12-03",
  "market": [
    {"symbol":"SPY","close":739.18,"blueUp":744.14,"blueDn":732.47,
     "position":1,"blueOverYellow":0,"breached":false}
  ],
  "breachCount": 0,
  "quotaPct": 100,
  "watchlist": [{"symbol":"US.QQQ","level":"daily","cdDate":"2026-11-27","source":"cd","days":7}],
  "positions": [],
  "ledger": [],
  "concepts": [{"concept":"量子计算","sub":null,"level":"日线","members":5,"buyHits":0,"sellHits":0}],
  "gaps": ["只有日线；分钟级未接入"]
}
```

**`GET /api/stock/{sym}?level=daily`**
```json
{
  "symbol": "US.SPY",
  "level": "daily",
  "bars": [{"ts":"2026-12-03","o":738.0,"h":741.2,"l":737.5,"c":739.18}],
  "blueUpper": [744.14], "blueLower": [732.47],
  "yellowUpper": [753.59], "yellowLower": [744.79],
  "cdBuy":  ["2026-09-17"],
  "cdSell": ["2026-08-19"],
  "events": []
}
```

**`POST /api/watchlist`**
```json
{"symbol":"US.QQQ","level":"daily","action":"remove","reason":"跌破下沿"}
```

### 5.3 必须实现的规则（PRD 第四章）

| 规则 | 在哪实现 |
|---|---|
| 穿出 = 昨收≤昨上沿 且 今收>今上沿 | `indicators.py` 或 server 里单独函数 |
| CD 只入池不买 | 前端逻辑：观察列表和开仓按钮分开 |
| 一次入池只开一次 | 事件推导时检查 |
| 盘中不记账 | 更新任务里丢掉最后一根未完成 K 线 |
| 并发锁 | `data/.update.lock` 文件锁 |
| 事件幂等 | 写前查 `(date,type,symbol,level)` 是否已存在 |

## 六、验收

做完后应该能：

1. `uvicorn server.main:app` 启动，浏览器打开 `http://localhost:8000`
2. 看到真实的大盘四指数状态和额度
3. 点标的能看真 K 线（5 个周期可切）
4. 点"人工移出"能移除，且 `events.jsonl` 多一条记录
5. 所有数字都能在 L1/L2 输出里找到

## 七、明确不做

- 移动端适配（PRD 第七章）
- 用户系统
- 回测功能
- 自动交易
- 消息推送

## 八、参考资料

| 文档 | 用途 |
|---|---|
| `../PRD.md` | **产品规格书，必读** |
| `../蓝黄梯子-思想体系.md` | 为什么这么设计 |
| `../蓝黄梯子-执行手册.md` | 具体规则细节 |
| `../state/README.md` | 事件格式 |
| `../concepts/concepts.json` | 概念定义 |
