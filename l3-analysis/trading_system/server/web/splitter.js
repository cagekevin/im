"use strict";
// 分栏拖拽：左右两栏之间的分隔条可拖动调宽，双击复位；宽度只落 localStorage，不改其它模块状态。
// 统一只写所在分栏容器的 --pane-left；默认值由各分栏类的 CSS 给出。
const SPLITTERS = {
  detail: { grid: ".detail-layout", min: 140, minRight: 360, maxFrac: 0.45 },
  stocks: { grid: ".stock-workspace", min: 200, minRight: 360, maxFrac: 0.6 },
};
const STORAGE_KEY = "split-width:";
function cfgOf(splitter) {
  const key = splitter?.dataset.splitter;
  return key && SPLITTERS[key] ? { ...SPLITTERS[key], key } : null;
}

function clampWidth(cfg, grid, width) {
  const total = grid.getBoundingClientRect().width;
  const max = Math.max(cfg.min, Math.min(total - cfg.minRight, total * cfg.maxFrac));
  return Math.round(Math.min(Math.max(width, cfg.min), max));
}

function applyWidth(cfg, grid, width) {
  grid.style.setProperty("--pane-left", width + "px");
  try { localStorage.setItem(STORAGE_KEY + cfg.key, String(width)); } catch {}
}

function resetWidth(cfg, grid) {
  grid.style.removeProperty("--pane-left");
  try { localStorage.removeItem(STORAGE_KEY + cfg.key); } catch {}
}

// 页面渲染出分栏容器后调用：把该容器上次拖拽保存的宽度写回 --pane-left。
export function applySplitWidths(root = document) {
  for (const [key, cfg] of Object.entries(SPLITTERS)) {
    const grid = root.querySelector(cfg.grid);
    if (!grid) continue;
    try {
      const saved = Number(localStorage.getItem(STORAGE_KEY + key));
      if (Number.isFinite(saved) && saved >= cfg.min) grid.style.setProperty("--pane-left", clampWidth(cfg, grid, saved) + "px");
    } catch {}
  }
}

function startDrag(e, splitter, cfg) {
  const grid = splitter.closest(cfg.grid), left = splitter.previousElementSibling;
  if (!grid || !left) return;
  e.preventDefault();
  const startX = e.clientX, startWidth = left.getBoundingClientRect().width;
  splitter.classList.add("dragging");
  document.body.classList.add("split-dragging");
  splitter.setPointerCapture?.(e.pointerId);
  const move = ev => applyWidth(cfg, grid, clampWidth(cfg, grid, startWidth + ev.clientX - startX));
  const end = () => {
    splitter.classList.remove("dragging");
    document.body.classList.remove("split-dragging");
    splitter.removeEventListener("pointermove", move);
    splitter.removeEventListener("pointerup", end);
    splitter.removeEventListener("pointercancel", end);
  };
  splitter.addEventListener("pointermove", move);
  splitter.addEventListener("pointerup", end);
  splitter.addEventListener("pointercancel", end);
}

function keyResize(e, splitter, cfg) {
  if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
  const grid = splitter.closest(cfg.grid), left = splitter.previousElementSibling;
  if (!grid || !left) return;
  e.preventDefault();
  applyWidth(cfg, grid, clampWidth(cfg, grid, left.getBoundingClientRect().width + (e.key === "ArrowLeft" ? -16 : 16)));
}

export function bindSplitters() {
  document.addEventListener("pointerdown", e => {
    const splitter = e.target.closest?.("[data-splitter]");
    const cfg = cfgOf(splitter);
    if (cfg) startDrag(e, splitter, cfg);
  });
  document.addEventListener("dblclick", e => {
    const splitter = e.target.closest?.("[data-splitter]");
    const cfg = cfgOf(splitter);
    if (!cfg) return;
    const grid = splitter.closest(cfg.grid);
    if (grid) resetWidth(cfg, grid);
  });
  document.addEventListener("keydown", e => {
    const splitter = e.target.closest?.("[data-splitter]");
    const cfg = cfgOf(splitter);
    if (cfg) keyResize(e, splitter, cfg);
  });
}
