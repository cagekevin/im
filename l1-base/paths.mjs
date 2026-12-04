// L1 唯一路径入口（JS 侧）。任何 L1 脚本需要落盘位置，只能从这里取。
// 2026-12-05：K 线数据从仓库根 data/kline 归位到 l1-base/data/kline。
// 以前每个脚本各写 join(HERE,'..','..') 推仓库根，改一次目录要改 N 处、必然漏。
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));

// l1-base/ 根（paths.mjs 所在目录）
export const L1_ROOT = HERE;

// 工作区根（l1-base 的上一级）
export const ROOT = join(HERE, '..');

// L1 原始数据根：l1-base/data/
export const DATA_ROOT = join(HERE, 'data');

// K 线数据根：l1-base/data/kline/
export const KLINE_ROOT = join(DATA_ROOT, 'kline');

// 某个周期的 K 线目录
export const klineDir = (period) => join(KLINE_ROOT, period);
