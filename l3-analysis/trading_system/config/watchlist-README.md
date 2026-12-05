# 交易清单（L3 的意图）

> **全系统只有两份清单，各在一端，中间不放。**

| # | 清单 | 本质 | 谁写 | 谁读 | 在哪 |
|---|---|---|---|---|---|
| 1 | 富途同步清单 | **事实**：富途自选里有什么 | `watchlist.mjs` 从富途拉 | `kline.mjs --list` | `l1-base/data/futu-watchlist/symbols.json` |
| 2 | 交易清单（本文件的数据） | **意图**：我要交易什么 | 人，手写 | `decide.watch_symbols()` | `trading_system/config/watchlist.json` |

**为什么不放 `common/`**：`common/` 的规矩是"哪一层都可能用、且不含业务含义"。
清单是业务含义本身。放进去 L2 就能 import 它、自己挑票，"纯计算"当场破功；
而且数据流会从单向（清单→L1 抓→L2 算）变成双向。

**为什么不放 `rules/config/`（已删）**：那是个公共配置堆，
L1 的适配器去仓库根读配置，等于 L1 的配置由仓库根决定。
配置跟着**读它的代码**走：L1 各源的在各自目录，L3 参数在 `trading_system/config/`。

**为什么不再有第三份**：`symbol_types.json`（富途 `get_stock_basicinfo` 的
57 ETF + 21 PLATE + 7 STOCK + 3 FUTURE）和富途同步清单里的 `type` 字段完全重复，
且全系统无人读取，2026-12-05 删除。

---

## 注册表

| 概念 | 成员数 | 出处 | 更新 |
|---|---|---|---|
| `量子计算` | 5 | 用户口述 + AI 按业务补全 | 2026-12-03 |
| `比特币概念` | 20 | 用户口述 + AI 按业务补全 | 2026-12-03 |

---

## 量子计算

**用户点名**：RGTI、IONQ、QBTS 等。

| 代码 | 公司 | 业务 |
|---|---|---|
| US.RGTI | Rigetti Computing, Inc. | 超导量子芯片、整机 |
| US.IONQ | IonQ, Inc. | 离子阱量子计算 |
| US.QBTS | D-Wave Quantum Inc. | 量子退火 |
| US.QUBT | Quantum Computing Inc. | 光子量子计算 |
| US.ARQQ | Arqit Quantum Inc. | 量子加密 |

**排除**：`QMCO`（Quantum Corp，名字带 Quantum 但做存储，不是量子计算）。

---

## 比特币概念

**用户点名**：COIN、HOOD、MSTR 等。

### 交易/持有类

| 代码 | 公司 | 业务 |
|---|---|---|
| US.COIN | Coinbase Global, Inc. | 交易所 |
| US.HOOD | Robinhood Markets, Inc. | 券商（含加密交易） |
| US.MSTR | Strategy Inc（原 MicroStrategy） | 比特币持仓公司 |

### 矿业类（自挖比特币）

| 代码 | 公司 | 备注 |
|---|---|---|
| US.MARA | MARA Holdings, Inc. | |
| US.RIOT | Riot Platforms, Inc. | |
| US.CLSK | CleanSpark, Inc. | |
| US.HUT | Hut 8 Corp. | |
| US.CORZ | Core Scientific, Inc. | 兼做 AI 数据中心托管 |
| US.CIFR | Cipher Digital Inc. | 原名 Cipher Mining |
| US.BTBT | Bit Digital, Inc. | |
| **US.IREN** | **IREN Ltd** | **原名 Iris Energy，用户 2026-12-03 点名补** |
| **US.WULF** | **TeraWulf Inc.** | AI 补 |
| **US.APLD** | **Applied Digital Corp.** | AI 补，兼做 AI 数据中心 |
| **US.BTDR** | **Bitdeer Technologies Group** | AI 补 |
| **US.HIVE** | **HIVE Digital Technologies Ltd.** | AI 补 |
| **US.ARBK** | **Argo Blockchain Plc** | AI 补 |

### 矿机/芯片类

| 代码 | 公司 | 备注 |
|---|---|---|
| US.CAN | Canaan Inc. | 矿机（ASIC） |
| US.SOS | SOS Ltd | 矿机 + 挖矿 |
| US.EBON | Ebang International | 矿机 |

### 其他加密相关

| 代码 | 公司 | 备注 |
|---|---|---|
| US.GLXY | Galaxy Digital Inc. | 加密金融服务、自营交易 |
| US.BKKT | Bakkt, Inc. | 加密托管/支付 |

### 待定（业务关联弱或不确定）

| 代码 | 公司 | 问题 |
|---|---|---|
| US.CEPO | Cantor Equity Partners I | SPAC，与币圈关系待查 |
| US.NCTY | The9 Ltd | 业务几经转型，是否仍算矿企待查 |

---

## 相关的 ETF（另外一件事，不算概念成员）

| 代码 | 产品 | 跟踪 |
|---|---|---|
| US.IBIT | iShares 比特币 ETF | 比特币现货 |
| US.BITB | Bitwise 比特币 ETF | 比特币现货 |
| US.LIST2594 | 量子计算概念（PLATE） | 概念指数 |
| US.LIST23920 | 加密储备概念（PLATE） | 概念指数 |
| US.LIST23921 | 加密矿企（PLATE） | 概念指数 |

**这些用来参考整体走势，不参与“集体行为”的成员计算。**

---

## 待确认

1. **比特币概念还有漏的吗？** BITF 在 SEC 未找到（可能已退市或改名），需确认
2. **量子计算还有漏的吗？** 除了已列的 5 个
3. **这些个股要拉 K 线吗？** 走 REST（不占 OpenD 额度）

