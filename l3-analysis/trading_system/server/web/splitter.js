"use strict";
// 分栏拖拽：左右两栏之间的分隔条可拖动调宽，双击复位；宽度只落 localStorage，不改其它模块状态。
const SPLITTERS = {
  detail: { grid: ".detail-layout", varName: "--detail-nav-w", min: 140, minRight: 360 },
  stocks: { grid: ".stock-workspace", varName: "--stocks-list-w", min: 200, minRight: 360 },
};
const STORAGE_KEY = "split-width:";

function clampWidth(cfg, grid, width) {
  const max = Math.max(cfg.min, grid.getBoundingClientRect().width - cfg.minRight);
  return Math.round(Math.min(Math.max(width, cfg.min), max));
}

function applyWidth(cfg, width) {
  document.documentElement.style.setProperty(cfg.varName, width + "px");
  try { localStorage.setItem(STORAGE_KEY + cfg.varName, String(width)); } catch {}
}

function resetWidth(cfg) {
  document.documentElement.style.removeProperty(cfg.varName);
  try { localStorage.removeItem(STORAGE_KEY + cfg.varName); } catch {}
}

function loadWidths() {
  for (const cfg of Object.values(SPLITTERS)) {
    try {
      const saved = Number(localStorage.getItem(STORAGE_KEY + cfg.varName));
      if (Number.isFinite(saved) && saved >= cfg.min) document.documentElement.style.setProperty(cfg.varName, saved + "px");
    } catch {}
  }
}

function startDrag(e, splitter) {
  const cfg = SPLITTERS[splitter.dataset.splitter];
  if (!cfg) return;
  const grid = splitter.closest(cfg.grid), left = splitter.previousElementSibling;
  if (!grid || !left) return;
  e.preventDefault();
  const startX = e.clientX, startWidth = left.getBoundingClientRect().width;
  splitter.classList.add("dragging");
  document.body.classList.add("split-dragging");
  splitter.setPointerCapture?.(e.pointerId);
  const move = ev => applyWidth(cfg, clampWidth(cfg, grid, startWidth + ev.clientX - startX));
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

function keyResize(e, splitter) {
  if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
  const cfg = SPLITTERS[splitter.dataset.splitter];
  if (!cfg) return;
  const grid = splitter.closest(cfg.grid), left = splitter.previousElementSibling;
  if (!grid || !left) return;
  e.preventDefault();
  applyWidth(cfg, clampWidth(cfg, grid, left.getBoundingClientRect().width + (e.key === "ArrowLeft" ? -16 : 16)));
}

export function bindSplitters() {
  loadWidths();
  document.addEventListener("pointerdown", e => {
    const splitter = e.target.closest?.("[data-splitter]");
    if (splitter) startDrag(e, splitter);
  });
  document.addEventListener("dblclick", e => {
    const splitter = e.target.closest?.("[data-splitter]");
    if (splitter && SPLITTERS[splitter.dataset.splitter]) resetWidth(SPLITTERS[splitter.dataset.splitter]);
  });
  document.addEventListener("keydown", e => {
    const splitter = e.target.closest?.("[data-splitter]");
    if (splitter) keyResize(e, splitter);
  });
}
