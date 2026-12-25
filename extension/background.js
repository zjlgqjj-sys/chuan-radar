/* ChuanRadar service worker: talks to the local radar on 127.0.0.1 only. */

"use strict";

const DEFAULT_API = "http://127.0.0.1:8765";

async function getApiBase() {
  try {
    const { apiBase } = await chrome.storage.local.get({ apiBase: DEFAULT_API });
    const base = String(apiBase || DEFAULT_API).replace(/\/+$/, "");
    return /^http:\/\/(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?$/i.test(base) ? base : null;
  } catch (err) {
    return DEFAULT_API;
  }
}

async function requestJson(path, options = {}) {
  const base = await getApiBase();
  if (!base) return { ok: false, error: "仅支持本机 HTTP 服务地址" };
  const controller = new AbortController();
  const timeoutMs = options.timeoutMs || 45000;
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(base + path, {
      method: options.method || "GET",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      body: options.body,
      redirect: "error",
      credentials: "omit",
      signal: controller.signal
    });
    const text = await res.text();
    let data;
    try {
      data = JSON.parse(text);
    } catch (err) {
      data = { ok: false, error: text.slice(0, 200) };
    }
    if (!res.ok) {
      return { ok: false, status: res.status, error: data.error || ("HTTP " + res.status), ...data };
    }
    return data;
  } catch (err) {
    const reason = err && err.name === "AbortError" ? "本地雷达响应超时" : ("连不上本地雷达：" + (err && err.message ? err.message : err));
    return { ok: false, offline: true, error: reason };
  } finally {
    clearTimeout(timer);
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  (async () => {
    if (!msg || typeof msg !== "object") {
      return { ok: false, error: "bad message" };
    }
    switch (msg.type) {
      case "cr:analyze":
        return requestJson("/analyze", {
          method: "POST",
          body: JSON.stringify({ items: Array.isArray(msg.items) ? msg.items : [] }),
          timeoutMs: 70000
        });
      case "cr:feedback":
        return requestJson("/feedback", {
          method: "POST",
          body: JSON.stringify(msg.payload || {}),
          timeoutMs: 15000
        });
      case "cr:health": {
        const [health, stats] = await Promise.all([requestJson("/health", { timeoutMs: 8000 }), requestJson("/stats", { timeoutMs: 8000 })]);
        return { ok: !!health.ok, health, stats };
      }
      default:
        return { ok: false, error: "unknown message type" };
    }
  })()
    .then((result) => sendResponse(result))
    .catch((err) => sendResponse({ ok: false, error: String(err) }));
  return true;
});
