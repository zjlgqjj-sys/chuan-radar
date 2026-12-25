"use strict";

const DEFAULT_API = "http://127.0.0.1:8765";
const $ = (id) => document.getElementById(id);

function normalizeBase(value) {
  let base = String(value || "").trim();
  if (!base) base = DEFAULT_API;
  if (!/^https?:\/\//i.test(base)) base = "http://" + base;
  base = base.replace(/\/+$/, "");
  return /^http:\/\/(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?$/i.test(base) ? base : "";
}

async function loadSettings() {
  const vals = await chrome.storage.local.get({ honestMode: false, showSincere: false, apiBase: DEFAULT_API });
  $("honestToggle").checked = !!vals.honestMode;
  $("showSincereToggle").checked = !!vals.showSincere;
  $("apiBase").value = normalizeBase(vals.apiBase);
  $("demoLink").href = (normalizeBase(vals.apiBase) || DEFAULT_API) + "/demo";
}

function renderOffline(message) {
  $("statusDot").className = "dot off";
  $("statusText").className = "status off";
  $("statusText").innerHTML = message;
}

async function refresh() {
  $("statusDot").className = "dot";
  $("statusText").className = "status";
  $("statusText").textContent = "正在连接本地雷达…";
  let resp;
  try {
    resp = await chrome.runtime.sendMessage({ type: "cr:health" });
  } catch (err) {
    resp = { ok: false, error: String(err) };
  }
  if (!resp || !resp.ok || !resp.health || !resp.health.ok) {
    const err = (resp && (resp.error || (resp.health && resp.health.error))) || "未知错误";
    renderOffline(
      "雷达离线：" + escapeHtml(err) +
      "<br>先在项目目录运行 <code>python -m chuanradar</code>，再点「刷新状态」。"
    );
    $("statCache").textContent = "-";
    $("statUp").textContent = "-";
    $("statDown").textContent = "-";
    return;
  }
  const eng = resp.health.engine || {};
  const stats = resp.stats || {};
  $("statusDot").className = "dot ok";
  $("statusText").className = "status";
  const engineLabel = eng.active === "llm"
    ? "LLM 引擎 · " + escapeHtml(eng.model || "?")
    : "本地启发式引擎 · 离线可跑";
  $("statusText").innerHTML = "在线 · " + engineLabel + "<br><span style=\"color:#7f8da3;font-size:11px\">B 站评论区已可巡逻；无感时先刷新一下 B 站页面</span>";
  $("statCache").textContent = stats.cache_entries ?? 0;
  $("statUp").textContent = stats.feedback_up ?? 0;
  $("statDown").textContent = stats.feedback_down ?? 0;
}

function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function saveSettings() {
  const base = normalizeBase($("apiBase").value);
  if (!base) return renderOffline("仅支持本机 HTTP 地址，例如 http://127.0.0.1:8765");
  await chrome.storage.local.set({ apiBase: base });
  $("apiBase").value = base;
  $("demoLink").href = base + "/demo";
  await refresh();
}

document.addEventListener("DOMContentLoaded", async () => {
  await loadSettings();
  $("honestToggle").addEventListener("change", async (evt) => {
    await chrome.storage.local.set({ honestMode: evt.target.checked });
  });
  $("showSincereToggle").addEventListener("change", async (evt) => {
    await chrome.storage.local.set({ showSincere: evt.target.checked });
  });
  $("refreshBtn").addEventListener("click", refresh);
  $("saveBtn").addEventListener("click", saveSettings);
  $("apiBase").addEventListener("keydown", (evt) => {
    if (evt.key === "Enter") saveSettings();
  });
  await refresh();
});
