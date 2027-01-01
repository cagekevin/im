"use strict";
// 页面级异常页：任何模块加载/启动/运行错误都在这里显示，避免整页白屏。
(function () {
  let shown = false;
  let styleInjected = false;

  function injectStyle() {
    if (styleInjected) return;
    styleInjected = true;
    const style = document.createElement("style");
    style.id = "fatal-error-style";
    style.textContent = `
#fatal-error-page{position:fixed;inset:0;z-index:9999;overflow:auto;padding:32px 20px;background:var(--bg,#f5f5f7);color:var(--text,#1d1d1f);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif;font-size:14px;line-height:1.5;}
#fatal-error-page .fatal-card{max-width:860px;margin:8vh auto 0;padding:28px;background:var(--surface,#fff);border:1px solid var(--line,#dedee3);border-radius:12px;box-shadow:0 12px 40px rgba(29,29,31,.08);}
#fatal-error-page .fatal-badge{display:inline-block;padding:2px 8px;margin-bottom:10px;border-radius:999px;background:var(--down-soft,#fbeceb);color:var(--down,#c63c39);font-size:12px;font-weight:600;}
#fatal-error-page h1{margin:0 0 8px;font-size:22px;line-height:1.3;}
#fatal-error-page .fatal-lead{margin:0 0 18px;color:var(--muted,#6e6e73);}
#fatal-error-page .fatal-meta{display:grid;gap:6px;margin-bottom:16px;padding:12px 14px;background:var(--surface-subtle,#f8f8fa);border:1px solid var(--line-soft,#e9e9ed);border-radius:8px;font-size:13px;word-break:break-all;}
#fatal-error-page .fatal-meta div{display:flex;gap:10px;}
#fatal-error-page .fatal-meta span{flex:0 0 42px;color:var(--muted,#6e6e73);}
#fatal-error-page .fatal-meta b{font-weight:500;}
#fatal-error-page .fatal-label{margin:14px 0 6px;color:var(--muted,#6e6e73);font-size:12px;font-weight:600;}
#fatal-error-page pre{margin:0;padding:12px 14px;max-height:320px;overflow:auto;white-space:pre-wrap;word-break:break-word;background:#f8f8fa;border:1px solid var(--line-soft,#e9e9ed);border-radius:8px;color:#1d1d1f;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;}
#fatal-error-page .fatal-actions{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:20px;}
#fatal-error-page button{padding:7px 14px;border:1px solid var(--line-strong,#c9cad2);border-radius:8px;background:var(--surface,#fff);color:var(--text,#1d1d1f);font:inherit;cursor:pointer;}
#fatal-error-page button:hover{background:var(--control-hover,#f0f0f3);}
#fatal-error-page button#fatal-reload{border-color:var(--blue,#007aff);background:var(--blue,#007aff);color:#fff;}
#fatal-error-page button#fatal-reload:hover{background:var(--blue-strong,#0064d2);}
#fatal-error-page .fatal-copy-tip{color:var(--muted,#6e6e73);font-size:12px;}
`;
    (document.head || document.documentElement).appendChild(style);
  }

  function describe(reason, fallback) {
    if (reason instanceof Error) {
      return { message: reason.message || String(reason), stack: reason.stack || "" };
    }
    if (reason && typeof reason === "object") {
      const message = reason.message ? String(reason.message) : String(reason);
      return { message: message, stack: reason.stack ? String(reason.stack) : "" };
    }
    return { message: String(reason == null ? (fallback || "未知错误") : reason), stack: "" };
  }

  function showError(info) {
    if (shown) return;
    shown = true;
    const data = {
      title: info.title || "页面加载失败",
      message: info.message || "未知错误",
      stack: info.stack || "",
      source: info.source || "",
      url: location.href,
      time: new Date().toLocaleString(),
    };
    const mount = function () {
      if (document.getElementById("fatal-error-page")) return;
      injectStyle();
      const page = document.createElement("div");
      page.id = "fatal-error-page";
      page.setAttribute("role", "alert");
      page.setAttribute("aria-live", "assertive");
      page.innerHTML =
        '<div class="fatal-card">' +
          '<div class="fatal-badge">页面异常</div>' +
          '<h1></h1>' +
          '<p class="fatal-lead">页面没有正常加载，请刷新重试；若反复出现，请把下方错误信息发给开发者。</p>' +
          '<div class="fatal-meta">' +
            '<div><span>时间</span><b data-k="time"></b></div>' +
            '<div><span>页面</span><b data-k="url"></b></div>' +
            '<div data-k="source-row"><span>位置</span><b data-k="source"></b></div>' +
          '</div>' +
          '<div class="fatal-label">错误信息</div>' +
          '<pre data-k="message"></pre>' +
          '<div data-k="stack-wrap"><div class="fatal-label">调用栈</div><pre data-k="stack"></pre></div>' +
          '<div class="fatal-actions">' +
            '<button type="button" id="fatal-reload">重新加载</button>' +
            '<button type="button" id="fatal-home">返回首页</button>' +
            '<button type="button" id="fatal-copy">复制错误信息</button>' +
            '<span class="fatal-copy-tip" id="fatal-copy-tip"></span>' +
          '</div>' +
        '</div>';
      const set = (key, value) => {
        const el = page.querySelector('[data-k="' + key + '"]');
        if (el) el.textContent = value;
      };
      page.querySelector("h1").textContent = data.title;
      set("time", data.time);
      set("url", data.url);
      set("source", data.source);
      set("message", data.message);
      set("stack", data.stack);
      if (!data.source) page.querySelector('[data-k="source-row"]').hidden = true;
      if (!data.stack) page.querySelector('[data-k="stack-wrap"]').hidden = true;
      page.querySelector("#fatal-reload").addEventListener("click", () => location.reload());
      page.querySelector("#fatal-home").addEventListener("click", () => {
        location.href = "/#/market";
        location.reload();
      });
      page.querySelector("#fatal-copy").addEventListener("click", async () => {
        const text = [
          "时间: " + data.time,
          "页面: " + data.url,
          "错误: " + data.message,
          data.source ? "位置: " + data.source : "",
          data.stack ? "调用栈:\n" + data.stack : "",
        ].filter(Boolean).join("\n");
        const tip = page.querySelector("#fatal-copy-tip");
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(text);
          } else {
            const ta = document.createElement("textarea");
            ta.value = text;
            ta.style.position = "fixed";
            ta.style.opacity = "0";
            document.body.appendChild(ta);
            ta.select();
            document.execCommand("copy");
            ta.remove();
          }
          tip.textContent = "已复制";
        } catch (e) {
          tip.textContent = "复制失败，请手动选择错误信息";
        }
      });
      (document.body || document.documentElement).appendChild(page);
    };
    if (document.body) mount();
    else document.addEventListener("DOMContentLoaded", mount, { once: true });
  }

  window.__showFatalError = function (info) {
    showError(info && typeof info === "object" ? info : { message: String(info || "未知错误") });
  };

  window.addEventListener("error", function (event) {
    const target = event && event.target;
    if (target && target !== window && target.tagName) {
      const tag = String(target.tagName).toUpperCase();
      if ((tag === "SCRIPT" || tag === "LINK") && !target.getAttribute("data-error-ignored")) {
        const url = target.src || target.href || "";
        showError({
          title: "页面加载失败",
          message: "资源加载失败：" + url,
          source: url,
        });
      }
      return;
    }
    const info = describe(event && event.error, event && event.message);
    const source = [event && event.filename, event && event.lineno, event && event.colno]
      .filter((v) => v != null && v !== "").join(":");
    showError({
      title: window.__appBooted ? "页面运行异常" : "页面加载失败",
      message: info.message,
      stack: info.stack,
      source: source,
    });
  }, true);

  window.addEventListener("unhandledrejection", function (event) {
    const reason = event && event.reason;
    if (reason && (reason.name === "AbortError" || reason.code === 20)) return;
    const info = describe(reason, event && event.message);
    showError({
      title: window.__appBooted ? "页面运行异常" : "页面加载失败",
      message: info.message,
      stack: info.stack,
    });
  });

  window.setTimeout(function () {
    if (window.__appBooted) return;
    showError({
      title: "页面加载失败",
      message: "应用脚本未完成启动（可能是脚本加载失败或语法错误）。",
      stack: "",
    });
  }, 5000);
})();
