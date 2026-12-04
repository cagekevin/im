# 概念分组（L3 的观察意图，不是数据源配置）

> **概念 = 一组具体标的的名单**，不是 ETF 成分，不是 GICS 行业。
> 用途：集体行为打法——同概念多票同时出信号 = 板块级资金在动。
> 名称和 CIK 来自 SEC company_tickers.json（2026-12-03 查实）。

## 三类分开，不混

| 类别 | 是什么 | 举例 | 用途 |
|---|---|---|---|
| **概念** | 一组**个股**，按业务关联 | 量子计算、比特币 | 集体行为（同概念多票共振） |
| **ETF** | 产品，有份额/申赎/跟踪指数 | IBIT、BITB、KWEB | 另一件事：看资金流、跟踪误差 |
| **PLATE** | 富途的概念指数 | LIST2594 量子计算概念 | 概念的整体走势参考，**不当成员** |

**为什么不混**：ETF 的波动来自申赎和跟踪误差，个股的波动来自业务和情绪。**混在一起算“集体行为”，等于把两种不同性质的东西当成同一个信号。**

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

