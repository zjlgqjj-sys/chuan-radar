/* ChuanRadar content script for Bilibili comment sections.
 *
 * One badge per comment.  Click / hover a badge to see the radar's 锐评 and
 * leave feedback.  "老实人模式" folds comments judged as high-confidence AI
 * or hard ads.  All elements are inline-styled or live in a shadow root so
 * Bilibili's theme CSS cannot break them.
 */

(() => {
  "use strict";

  if (window.__chuanRadarLoaded) return;
  window.__chuanRadarLoaded = true;

  const HONEST_MIN_SCORE = 80;
  const BATCH_SIZE = 6;
  const SCAN_INTERVAL_MS = 1800;

  const BADGE_BASE =
    "display:inline-flex;align-items:center;gap:5px;box-sizing:border-box;margin-left:8px;padding:1px 9px 1px 7px;" +
    "border-radius:999px;border:1px solid #d0d5dd;background:#f2f4f7;color:#475467;" +
    "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;" +
    "font-size:12px;font-weight:600;line-height:18px;vertical-align:middle;white-space:nowrap;" +
    "cursor:pointer;user-select:none;text-decoration:none;letter-spacing:.01em;";
  const BADGE_STYLES = {
    loading: "background:#f2f4f7;color:#667085;border-color:#d0d5dd;font-weight:500;",
    offline: "background:#fff1f0;color:#b42318;border-color:#ffc9c9;",
    chuan: "background:#fff4e5;color:#8a4b00;border-color:#ffd8a8;",
    ai: "background:#f0edff;color:#4b32c3;border-color:#d3c8ff;",
    ad: "background:#fff1f0;color:#b42318;border-color:#ffc9c9;",
    sincere: "background:#effaf3;color:#227a4b;border-color:#b7e8cf;font-weight:600;"
  };
  const FOLD_STYLE =
    "display:none;align-items:center;gap:8px;box-sizing:border-box;width:100%;margin:6px 0;padding:9px 13px;" +
    "border:1px dashed #ffc069;border-radius:10px;background:#fffbe6;color:#ad6800;" +
    "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;" +
    "font-size:13px;font-weight:500;line-height:20px;cursor:pointer;user-select:none;text-align:left;";

  const TOOLTIP_CSS = `
    :host { all: initial; }
    * { box-sizing: border-box; }
    .tt {
      display: none;
      position: fixed;
      z-index: 2147483647;
      width: max-content;
      max-width: 340px;
      padding: 11px 12px 10px;
      background: #1b1f27;
      color: #e8edf5;
      border: 1px solid #30394c;
      border-radius: 12px;
      box-shadow: 0 18px 50px rgba(0, 0, 0, .45);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      font-size: 13px;
      font-weight: 400;
      line-height: 1.55;
      text-align: left;
      white-space: normal;
      -webkit-font-smoothing: antialiased;
    }
    .tt.show { display: block; }
    .tt-head { display: flex; align-items: center; gap: 7px; margin-bottom: 5px; }
    .dot { width: 7px; height: 7px; border-radius: 50%; flex: none; background: #ffb020; box-shadow: 0 0 7px #ffb020; }
    .tt[data-label="ai"] .dot { background: #a78bfa; box-shadow: 0 0 7px #a78bfa; }
    .tt[data-label="ad"] .dot { background: #ff5c5c; box-shadow: 0 0 7px #ff5c5c; }
    .tt[data-label="sincere"] .dot { background: #3ddc97; box-shadow: 0 0 7px #3ddc97; }
    .tt-title { font-size: 12px; font-weight: 800; letter-spacing: .02em; color: #ffd28a; }
    .tt[data-label="ai"] .tt-title { color: #c4b5ff; }
    .tt[data-label="ad"] .tt-title { color: #ff9b9b; }
    .tt[data-label="sincere"] .tt-title { color: #7fe6b6; }
    .tt-reason { font-size: 13px; font-weight: 600; color: #f4f7fb; line-height: 1.55; margin-bottom: 8px; word-break: break-word; }
    .tt-reason::before { content: "“"; color: #fb7299; font-weight: 900; }
    .tt-reason::after { content: "”"; color: #fb7299; font-weight: 900; }
    .tt-scores { display: flex; gap: 5px; flex-wrap: wrap; margin-bottom: 9px; }
    .tt-chip { font-size: 11px; line-height: 18px; padding: 1px 7px; border-radius: 6px; background: #141922; border: 1px solid #2a3345; color: #9aa7ba; white-space: nowrap; }
    .tt-chip.hot { color: #fff; border-color: #5b6c8c; background: #263146; font-weight: 700; }
    .tt-feedback { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; padding-top: 8px; border-top: 1px solid #2a3345; }
    .tt-ask { font-size: 11px; color: #8d99ad; margin-right: 2px; }
    .tt-btn {
      border: 1px solid #344158; background: #202838; color: #d7e0ee; border-radius: 7px;
      padding: 3px 8px; font-family: inherit; font-size: 11px; line-height: 18px; font-weight: 600; cursor: pointer;
    }
    .tt-btn:hover:not(:disabled) { background: #2a364c; color: #fff; }
    .tt-btn:disabled { opacity: .45; cursor: default; }
    .tt-msg { font-size: 11px; color: #7fe6b6; }
    .tt-msg.err { color: #ff8f8f; }
    .tt-foot { font-size: 10px; color: #6f7b8f; margin-top: 7px; display: flex; justify-content: space-between; gap: 10px; }
  `;

  let honestMode = false;
  let showSincere = false; // default: only suspicious badges are painted on live pages
  let seq = 0;
  const records = new Map(); // id -> record
  const seenTextEls = new WeakSet();
  const queue = [];
  let flushing = false;
  let flushTimer = null;

  // ------------------------------------------------------------------
  // DOM helpers
  // ------------------------------------------------------------------

  function* walkDeep(root) {
    if (!root) return;
    const stack = [root];
    while (stack.length) {
      const node = stack.pop();
      if (!node) continue;
      if (node.nodeType !== 1 && node.nodeType !== 9 && node.nodeType !== 11) continue;
      yield node;
      if (node.nodeType === 1 && node.shadowRoot) stack.push(node.shadowRoot);
      const children = node.children;
      if (children) {
        for (let i = children.length - 1; i >= 0; i--) stack.push(children[i]);
      }
    }
  }

  function textOf(node) {
    let out = "";
    const visit = (n) => {
      if (!n) return;
      if (n.nodeType === 3) {
        out += n.nodeValue || "";
        return;
      }
      if (n.nodeType !== 1 && n.nodeType !== 9 && n.nodeType !== 11) return;
      if (n.nodeType === 1) {
        const tag = n.tagName;
        if (tag === "SCRIPT" || tag === "STYLE" || tag === "TEMPLATE") return;
        const cls = typeof n.className === "string" ? n.className : "";
        if (cls.indexOf("cr-badge") !== -1 || cls.indexOf("cr-fold-bar") !== -1) return;
        if (n.shadowRoot) visit(n.shadowRoot);
      }
      const kids = n.childNodes;
      if (kids) for (let i = 0; i < kids.length; i++) visit(kids[i]);
    };
    visit(node);
    return out.replace(/\s+/g, " ").trim();
  }

  function queryFirst(root, selectors) {
    for (const sel of selectors) {
      try {
        const found = root.querySelector(sel);
        if (found) return found;
      } catch (err) {
        // ignore invalid selector on unusual nodes
      }
    }
    return null;
  }

  function getTextElement(container) {
    try {
      if (container.matches && container.matches(".sub-reply-item")) {
        return queryFirst(container, [".sub-reply-text", ".reply-content", ".text"]);
      }
      if (container.matches && container.matches(".reply-item")) {
        return queryFirst(container, [".root-reply-container .reply-content", ".root-reply .reply-content", ".reply-content", ".text"]);
      }
      // New Bilibili comment components: <bili-comment-renderer> etc.
      if (container.shadowRoot) {
        const direct = queryFirst(container.shadowRoot, ["#content", ".reply-content", "bili-rich-text", "[class*='reply-content']"]);
        if (direct) return direct;
      }
      for (const node of walkDeep(container)) {
        if (node.nodeType !== 1 || !node.matches) continue;
        try {
          if (node.matches("#content, .reply-content, bili-rich-text, [class*='reply-content']")) return node;
        } catch (err) {
          // ignore
        }
      }
    } catch (err) {
      // ignore malformed DOM
    }
    return null;
  }

  function collectContainers() {
    const result = new Set();
    // Old comment DOM (light DOM)
    document.querySelectorAll(".reply-item, .sub-reply-item").forEach((el) => result.add(el));

    // New comment DOM (web components with shadow roots)
    const roots = Array.from(document.querySelectorAll("bili-comments"));
    if (roots.length) {
      for (const root of roots) {
        for (const node of walkDeep(root)) {
          if (node.nodeType !== 1 || !node.matches) continue;
          try {
            if (node.matches("bili-comment-renderer, bili-comment-reply-renderer")) result.add(node);
          } catch (err) {
            // ignore
          }
        }
      }
    } else {
      // Fallback for pages where <bili-comments> is not present / not yet upgraded.
      for (const node of walkDeep(document.body)) {
        if (node.nodeType !== 1 || !node.matches) continue;
        try {
          if (node.matches("bili-comment-renderer, bili-comment-reply-renderer")) result.add(node);
        } catch (err) {
          // ignore
        }
      }
    }
    return result;
  }

  // ------------------------------------------------------------------
  // Badge painting / record lifecycle
  // ------------------------------------------------------------------

  function paintBadge(rec, state, label) {
    rec.state = state;
    rec.badge.dataset.crState = state;
    // Finished badges are coloured by their predicted label; other states
    // (loading / offline) have their own palette.
    const styleKey = state === "done" && rec.result ? rec.result.label : state;
    rec.badge.style.cssText = BADGE_BASE + (BADGE_STYLES[styleKey] || "");
    if (state !== "offline") rec.badge.removeAttribute("title");
    rec.labelNode.textContent = label;
    rec.badge.setAttribute("aria-label", "串子雷达：" + label);
  }

  function attachBadge(container, textEl, text) {
    const id = "cr-" + (++seq);
    const badge = document.createElement("span");
    badge.className = "cr-badge";
    badge.dataset.crId = id;
    badge.setAttribute("role", "button");
    badge.setAttribute("tabindex", "0");
    const dot = document.createElement("span");
    dot.style.cssText = "display:inline-block;width:6px;height:6px;border-radius:50%;background:currentColor;box-shadow:0 0 4px currentColor;flex:none;";
    const labelNode = document.createElement("span");
    labelNode.style.cssText = "display:inline;";
    badge.appendChild(dot);
    badge.appendChild(labelNode);
    const rec = {
      id,
      text,
      container,
      textEl,
      badge,
      labelNode,
      state: "loading",
      result: null,
      originalDisplay: container.style.display || "",
      foldBar: null,
      userUnfolded: false,
      feedbackVerdict: null,
      feedbackMsg: ""
    };
    paintBadge(rec, "loading", "雷达扫描中…");
    try {
      textEl.insertAdjacentElement("afterend", badge);
    } catch (err) {
      if (textEl.parentNode) textEl.parentNode.appendChild(badge);
      else return;
    }
    records.set(id, rec);

    badge.addEventListener("click", (evt) => {
      evt.preventDefault();
      evt.stopPropagation();
      if (rec.state === "offline") {
        retryRecord(rec);
        return;
      }
      if (rec.result) showTooltip(rec, rec.result, true);
    });
    badge.addEventListener("keydown", (evt) => {
      if (evt.key === "Enter" || evt.key === " ") {
        evt.preventDefault();
        if (rec.result) showTooltip(rec, rec.result, true);
        else if (rec.state === "offline") retryRecord(rec);
      }
    });
    badge.addEventListener("mouseenter", () => {
      if (!rec.result) return;
      clearTimeout(hoverTimer);
      clearTimeout(hideTimer);
      hoverTimer = setTimeout(() => {
        if (rec.result && (!pinned || ttRec === rec)) showTooltip(rec, rec.result, false);
      }, 180);
    });
    badge.addEventListener("mouseleave", () => {
      clearTimeout(hoverTimer);
      if (!pinned) {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(hideTooltip, 280);
      }
    });

    enqueue(rec);
  }

  function retryRecord(rec) {
    if (rec.state !== "offline") return;
    paintBadge(rec, "loading", "雷达重连中…");
    enqueue(rec);
  }

  function enqueue(rec) {
    queue.push(rec);
    scheduleFlush();
  }

  function scheduleFlush() {
    if (flushing || flushTimer) return;
    flushTimer = setTimeout(() => {
      flushTimer = null;
      flushQueue();
    }, 180);
  }

  async function flushQueue() {
    if (flushing) return;
    flushing = true;
    try {
      while (queue.length) {
        const batch = queue.splice(0, BATCH_SIZE);
        const items = batch.map((rec) => ({ id: rec.id, text: rec.text }));
        let resp;
        try {
          resp = await chrome.runtime.sendMessage({ type: "cr:analyze", items });
        } catch (err) {
          resp = { ok: false, error: String(err) };
        }
        if (resp && resp.ok && Array.isArray(resp.results)) {
          const byId = new Map(resp.results.map((r) => [r.id, r]));
          for (const rec of batch) {
            const res = byId.get(rec.id);
            if (res) applyResult(rec, res);
            else markOffline(rec);
          }
        } else {
          for (const rec of batch) markOffline(rec);
        }
      }
    } finally {
      flushing = false;
      if (queue.length) scheduleFlush();
    }
  }

  function markOffline(rec) {
    paintBadge(rec, "offline", "雷达离线");
    rec.badge.title = "本地雷达离线：先在项目目录运行 python -m chuanradar，再点此重试";
  }

  function applyResult(rec, res) {
    rec.result = res;
    paintBadge(rec, "done", `${res.label_name} ${res.score}%`);
    rec.badge.dataset.crLabel = res.label;
    applyBadgeVisibility(rec);
    applyHonestToRecord(rec);
    if (ttRec === rec && ttRoot && ttRoot.classList.contains("show")) {
      fillTooltip(rec, res);
    }
  }

  // Live Bilibili pages can have hundreds of normal comments.  To avoid
  // painting "真情实感 96%" on every "999", sincere badges are hidden by
  // default; the popup has a switch to show every badge if you want that.
  function applyBadgeVisibility(rec) {
    if (!rec || !rec.badge) return;
    const hide = !!(rec.result && rec.result.label === "sincere" && !showSincere);
    rec.badge.style.display = hide ? "none" : "inline-flex";
  }

  // ------------------------------------------------------------------
  // Honest mode (老实人模式)
  // ------------------------------------------------------------------

  function shouldFold(rec) {
    if (!honestMode || !rec.result || rec.userUnfolded) return false;
    const res = rec.result;
    return (res.label === "ai" || res.label === "ad") && res.score >= HONEST_MIN_SCORE;
  }

  function collapse(rec) {
    if (!rec.container || !rec.container.parentNode) return;
    if (!rec.foldBar) {
      const bar = document.createElement("div");
      bar.className = "cr-fold-bar";
      bar.setAttribute("role", "button");
      bar.setAttribute("tabindex", "0");
      bar.style.cssText = FOLD_STYLE + "display:flex;";
      bar.textContent = `🧛 老实人模式已折叠：${rec.result.label_name} ${rec.result.score}%（点此展开）`;
      const unfold = (evt) => {
        if (evt) {
          evt.preventDefault();
          evt.stopPropagation();
        }
        rec.userUnfolded = true;
        unfoldRecord(rec);
      };
      bar.addEventListener("click", unfold);
      bar.addEventListener("keydown", (evt) => {
        if (evt.key === "Enter" || evt.key === " ") unfold(evt);
      });
      rec.container.parentNode.insertBefore(bar, rec.container);
      rec.foldBar = bar;
    }
    rec.foldBar.style.display = "flex";
    rec.container.style.display = "none";
  }

  function unfoldRecord(rec) {
    if (rec.container) rec.container.style.display = rec.originalDisplay || "";
    if (rec.foldBar) rec.foldBar.style.display = "none";
  }

  function applyHonestToRecord(rec) {
    if (shouldFold(rec)) collapse(rec);
    else unfoldRecord(rec);
  }

  function applyHonestToAll() {
    for (const rec of records.values()) applyHonestToRecord(rec);
  }

  // ------------------------------------------------------------------
  // Tooltip (shadow DOM, appended to <html>, fixed positioned)
  // ------------------------------------------------------------------

  let ttHost = null;
  let ttShadow = null;
  let ttRoot = null;
  let ttTitle = null;
  let ttReason = null;
  let ttScores = null;
  let ttEngine = null;
  let ttMsg = null;
  let ttUp = null;
  let ttDown = null;
  let ttRec = null;
  let pinned = false;
  let hideTimer = null;
  let hoverTimer = null;

  const SHORT_NAMES = [
    ["chuan", "串味"],
    ["ai", "AI"],
    ["ad", "硬广"],
    ["sincere", "真情"]
  ];
  const TITLE_NAMES = {
    chuan: "疑似反串 · 串味",
    ai: "AI 水军",
    ad: "硬广",
    sincere: "真情实感"
  };

  function ensureTooltip() {
    if (ttHost) return;
    ttHost = document.createElement("div");
    ttHost.id = "cr-tooltip-host";
    ttHost.style.cssText = "all:initial;position:fixed;left:0;top:0;width:0;height:0;z-index:2147483647;";
    ttShadow = ttHost.attachShadow({ mode: "open" });
    ttShadow.innerHTML =
      `<style>${TOOLTIP_CSS}</style>` +
      `<div class="tt" role="dialog" aria-label="串子雷达锐评">` +
      `<div class="tt-head"><span class="dot"></span><span class="tt-title"></span></div>` +
      `<div class="tt-reason"></div>` +
      `<div class="tt-scores"></div>` +
      `<div class="tt-feedback"><span class="tt-ask">雷达准不准？</span>` +
      `<button type="button" class="tt-btn" data-v="up">准，加鸡腿</button>` +
      `<button type="button" class="tt-btn" data-v="down">离谱，误伤</button>` +
      `<span class="tt-msg"></span></div>` +
      `<div class="tt-foot"><span class="tt-engine"></span><span>娱乐向参考</span></div>` +
      `</div>`;
    ttRoot = ttShadow.querySelector(".tt");
    ttTitle = ttShadow.querySelector(".tt-title");
    ttReason = ttShadow.querySelector(".tt-reason");
    ttScores = ttShadow.querySelector(".tt-scores");
    ttEngine = ttShadow.querySelector(".tt-engine");
    ttMsg = ttShadow.querySelector(".tt-msg");
    ttUp = ttShadow.querySelector('[data-v="up"]');
    ttDown = ttShadow.querySelector('[data-v="down"]');

    ttUp.addEventListener("click", () => submitFeedback("up"));
    ttDown.addEventListener("click", () => submitFeedback("down"));
    ttRoot.addEventListener("mouseenter", () => clearTimeout(hideTimer));
    ttRoot.addEventListener("mouseleave", () => {
      if (!pinned) {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(hideTooltip, 240);
      }
    });
    document.documentElement.appendChild(ttHost);
  }

  function fillTooltip(rec, res) {
    ttRoot.dataset.label = res.label;
    ttTitle.textContent = `${TITLE_NAMES[res.label] || res.label_name} ${res.score}%`;
    ttReason.textContent = res.reason || "";
    ttScores.textContent = "";
    for (const [key, name] of SHORT_NAMES) {
      const chip = document.createElement("span");
      chip.className = "tt-chip" + (res.label === key ? " hot" : "");
      chip.textContent = `${name} ${(res.scores && res.scores[key] !== undefined) ? res.scores[key] : "-"}`;
      ttScores.appendChild(chip);
    }
    ttEngine.textContent = "引擎: " + (res.engine || "unknown");
    ttMsg.className = "tt-msg";
    if (rec.feedbackVerdict) {
      ttUp.disabled = true;
      ttDown.disabled = true;
      ttMsg.textContent = rec.feedbackMsg || (rec.feedbackVerdict === "up" ? "已记录：雷达准了 ✓" : "已记录：误伤案例 +1");
    } else {
      ttUp.disabled = false;
      ttDown.disabled = false;
      ttMsg.textContent = "";
    }
  }

  function positionTooltip(anchor) {
    if (!ttRoot || !anchor) return;
    const r = anchor.getBoundingClientRect();
    const box = ttRoot.getBoundingClientRect();
    const margin = 8;
    let left = r.left;
    if (left + box.width > window.innerWidth - margin) left = window.innerWidth - box.width - margin;
    if (left < margin) left = margin;
    let top = r.bottom + margin;
    if (top + box.height > window.innerHeight - margin) top = r.top - box.height - margin;
    if (top < margin) top = margin;
    ttRoot.style.left = Math.round(left) + "px";
    ttRoot.style.top = Math.round(top) + "px";
  }

  function showTooltip(rec, res, pin) {
    ensureTooltip();
    clearTimeout(hideTimer);
    clearTimeout(hoverTimer);
    if (pin) pinned = true;
    ttRec = rec;
    fillTooltip(rec, res);
    ttRoot.classList.add("show");
    positionTooltip(rec.badge);
  }

  function hideTooltip() {
    clearTimeout(hideTimer);
    clearTimeout(hoverTimer);
    if (ttRoot) ttRoot.classList.remove("show");
    ttRec = null;
    pinned = false;
  }

  async function submitFeedback(verdict) {
    const rec = ttRec;
    if (!rec || !rec.result || rec.feedbackVerdict) return;
    const res = rec.result;
    ttUp.disabled = true;
    ttDown.disabled = true;
    ttMsg.className = "tt-msg";
    ttMsg.textContent = "记录中…";
    let resp;
    try {
      resp = await chrome.runtime.sendMessage({
        type: "cr:feedback",
        payload: {
          comment_hash: res.text_hash,
          label: res.label,
          score: res.score,
          verdict,
          engine: res.engine || "unknown"
        }
      });
    } catch (err) {
      resp = { ok: false, error: String(err) };
    }
    if (resp && resp.ok) {
      rec.feedbackVerdict = verdict;
      rec.feedbackMsg = verdict === "up" ? "已记录：雷达准了 ✓" : "已记录：误伤案例 +1";
      ttMsg.textContent = rec.feedbackMsg;
    } else {
      ttMsg.className = "tt-msg err";
      ttMsg.textContent = "反馈没记上：" + ((resp && resp.error) || "本地雷达离线");
      ttUp.disabled = false;
      ttDown.disabled = false;
    }
  }

  document.addEventListener(
    "mousedown",
    (evt) => {
      if (!ttRoot || !ttRoot.classList.contains("show")) return;
      const path = evt.composedPath ? evt.composedPath() : [];
      if (path.includes(ttHost)) return;
      if (ttRec && ttRec.badge && path.includes(ttRec.badge)) return;
      hideTooltip();
    },
    true
  );
  window.addEventListener(
    "scroll",
    () => {
      if (ttRoot && ttRoot.classList.contains("show")) {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(hideTooltip, 80);
      }
    },
    true
  );
  window.addEventListener("resize", hideTooltip);

  // ------------------------------------------------------------------
  // Scan loop
  // ------------------------------------------------------------------

  function scan() {
    if (document.hidden) return;
    const containers = collectContainers();
    for (const container of containers) {
      const textEl = getTextElement(container);
      if (!textEl || seenTextEls.has(textEl)) continue;
      const text = textOf(textEl);
      if (!text || text.length < 2) continue;
      seenTextEls.add(textEl);
      attachBadge(container, textEl, text);
    }
  }

  // ------------------------------------------------------------------
  // Boot / settings
  // ------------------------------------------------------------------

  let scanTimer = null;
  function scheduleScan(delay) {
    if (scanTimer) return;
    scanTimer = setTimeout(() => {
      scanTimer = null;
      scan();
    }, typeof delay === "number" ? delay : 320);
  }

  try {
    chrome.storage.local.get({ honestMode: false, showSincere: false }, (vals) => {
      honestMode = !!vals.honestMode;
      showSincere = !!vals.showSincere;
      applyHonestToAll();
      for (const rec of records.values()) applyBadgeVisibility(rec);
    });
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area !== "local") return;
      if (changes.honestMode) {
        honestMode = !!changes.honestMode.newValue;
        if (!honestMode) {
          for (const rec of records.values()) rec.userUnfolded = false;
        }
        applyHonestToAll();
      }
      if (changes.showSincere) {
        showSincere = !!changes.showSincere.newValue;
        for (const rec of records.values()) applyBadgeVisibility(rec);
        if (!showSincere && ttRec && ttRec.result && ttRec.result.label === "sincere") hideTooltip();
      }
    });
  } catch (err) {
    // extension context can be invalidated after a reload; scanning still works
  }

  const observer = new MutationObserver(() => scheduleScan(360));
  observer.observe(document.documentElement, { childList: true, subtree: true });
  setInterval(scan, SCAN_INTERVAL_MS);
  scan();
})();
