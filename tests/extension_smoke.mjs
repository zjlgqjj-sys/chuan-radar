import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const contentJs = fs.readFileSync(path.join(__dirname, "..", "extension", "content.js"), "utf8");
// Start the local service first: python -m chuanradar --mode heuristic
const API = process.env.CHUANRADAR_API || "http://127.0.0.1:8765";
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

function makeChrome(state, calls) {
  const listeners = [];
  return {
    storage: {
      local: {
        get(defaults, cb) {
          const vals = typeof defaults === "string" ? { [defaults]: state[defaults] } : { ...defaults, ...state };
          setTimeout(() => cb(vals), 0);
        },
        set(obj) {
          Object.assign(state, obj);
          for (const l of listeners) l(Object.fromEntries(Object.keys(obj).map((k) => [k, { newValue: obj[k] }])), "local");
          return Promise.resolve();
        }
      },
      onChanged: { addListener(fn) { listeners.push(fn); } }
    },
    runtime: {
      async sendMessage(msg) {
        calls.push(msg);
        if (msg.type === "cr:analyze") {
          const r = await fetch(API + "/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ items: msg.items }) });
          return r.json();
        }
        if (msg.type === "cr:feedback") {
          const r = await fetch(API + "/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(msg.payload) });
          return r.json();
        }
        throw new Error("unknown message " + msg.type);
      }
    }
  };
}

function oldDomHtml() {
  return `<!doctype html><html><body>
    <div class="reply-list">
      <div class="reply-item" id="r1">
        <div class="root-reply-container"><div class="root-reply">
          <div class="user-info">赛博丁真</div>
          <div class="reply-content">不会真有人觉得这五分钟就能学会吧？建议直接申遗，毕竟已经是人类科技天花板了，遥遥领先，赢麻了。</div>
          <div class="sub-reply-list">
            <div class="sub-reply-item" id="s1">
              <div class="sub-reply-text">讲得真清楚，三连了，谢谢up主，辛苦了！</div>
            </div>
          </div>
        </div></div>
      </div>
      <div class="reply-item" id="r2">
        <div class="root-reply-container"><div class="root-reply">
          <div class="reply-content">学生党看过来！免费领取内部考研资料，私信我秒发，仅限前50名，手慢无～主页置顶还有更多福利</div>
        </div></div>
      </div>
    </div>
  </body></html>`;
}

async function testOldDom() {
  const state = { honestMode: false, showSincere: false };
  const calls = [];
  const dom = new JSDOM(oldDomHtml(), {
    url: "https://www.bilibili.com/video/BVtest",
    runScripts: "dangerously",
    pretendToBeVisual: true,
    beforeParse(win) { win.chrome = makeChrome(state, calls); }
  });
  const { window } = dom;
  window.eval(contentJs);
  await wait(900);
  const doc = window.document;
  const badges = [...doc.querySelectorAll(".cr-badge")];
  console.log("old DOM badges:", badges.map((b) => b.textContent));
  assert.equal(badges.length, 3, "one badge per old-DOM comment (including sub reply)");
  const r1badge = doc.querySelector("#r1 .root-reply-container .root-reply > .cr-badge");
  assert.ok(r1badge, "badge inserted after root .reply-content");
  assert.match(r1badge.textContent, /^(串味|AI 水军|硬广|真情实感) \d+%$/);
  assert.ok(r1badge.textContent.startsWith("串味"), "sarcastic comment flagged as chuan: " + r1badge.textContent);
  assert.match(r1badge.style.cssText, /#fff4e5|rgb\(255,\s*244,\s*229\)/i, "chuan badge gets amber palette");
  const s1badge = doc.querySelector("#s1 .cr-badge");
  assert.ok(s1badge, "sub reply badge exists");
  assert.ok(s1badge.textContent.startsWith("真情实感"), "thanks sub reply sincere: " + s1badge.textContent);
  assert.equal(s1badge.style.display, "none", "sincere badge hidden by default on live pages");
  assert.notEqual(r1badge.style.display, "none", "suspicious badge stays visible");
  const r2badge = doc.querySelector("#r2 .cr-badge");
  assert.ok(r2badge.textContent.startsWith("硬广"), "ad flagged");
  assert.match(r2badge.style.cssText, /#fff1f0|rgb\(255,\s*241,\s*240\)/i, "ad badge gets red palette");
  // Turn on "show sincere badges" (popup switch) and verify the hidden one appears.
  await window.chrome.storage.local.set({ showSincere: true });
  await wait(80);
  assert.equal(s1badge.style.display, "inline-flex", "sincere badge appears after enabling showSincere");
  // analyze requests went through
  assert.ok(calls.some((c) => c.type === "cr:analyze"));
  // hover/click tooltip
  r1badge.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await wait(50);
  const host = doc.getElementById("cr-tooltip-host");
  assert.ok(host && host.shadowRoot, "tooltip shadow host exists");
  const tt = host.shadowRoot.querySelector(".tt");
  assert.ok(tt.classList.contains("show"), "tooltip shown after click");
  const title = host.shadowRoot.querySelector(".tt-title").textContent;
  const reason = host.shadowRoot.querySelector(".tt-reason").textContent;
  console.log("tooltip:", title, "|", reason);
  assert.match(title, /^疑似反串 · 串味 \d+%$/);
  assert.ok(reason.length > 5);
  assert.equal(host.shadowRoot.querySelectorAll(".tt-chip").length, 4);
  // feedback
  host.shadowRoot.querySelector('[data-v="up"]').click();
  await wait(350);
  const msg = host.shadowRoot.querySelector(".tt-msg").textContent;
  console.log("feedback msg:", msg);
  assert.ok(msg.includes("已记录"), "feedback success message");
  assert.equal(host.shadowRoot.querySelector('[data-v="up"]').disabled, true);
  // honest mode on: ad score should be >=80 and fold r2
  state.honestMode = true;
  await window.chrome.storage.local.set({ honestMode: true });
  await wait(100);
  const r2 = doc.getElementById("r2");
  assert.equal(r2.style.display, "none", "hard ad collapsed in honest mode");
  const fold = r2.previousElementSibling;
  assert.ok(fold && fold.classList.contains("cr-fold-bar"), "fold bar inserted before collapsed comment");
  console.log("fold text:", fold.textContent);
  assert.ok(fold.textContent.includes("硬广"));
  // manually expand
  fold.click();
  await wait(50);
  assert.equal(r2.style.display, "", "manual expand restores comment");
  assert.equal(fold.style.display, "none", "fold bar hides after expand");
  // off again
  await window.chrome.storage.local.set({ honestMode: false });
  await wait(50);
  assert.equal(r2.style.display, "");
  // new comment appended -> MutationObserver re-scan
  const newItem = doc.createElement("div");
  newItem.className = "reply-item";
  newItem.id = "r3";
  newItem.innerHTML = '<div class="root-reply-container"><div class="root-reply"><div class="reply-content">这是什么神仙方法，建议直接院士起步，遥遥领先。</div></div></div>';
  doc.querySelector(".reply-list").appendChild(newItem);
  await wait(2200);
  const r3badge = doc.querySelector("#r3 .cr-badge");
  assert.ok(r3badge, "mutated new comment gets badge");
  console.log("mutated comment badge:", r3badge.textContent);
  window.close();
}

function newDomHtml() {
  return `<!doctype html><html><body>
    <bili-comments id="bc"></bili-comments>
  </body></html>`;
}

async function testNewShadowDom() {
  const state = { honestMode: false };
  const calls = [];
  const dom = new JSDOM(newDomHtml(), {
    url: "https://www.bilibili.com/video/BVtest2",
    runScripts: "dangerously",
    pretendToBeVisual: true,
    beforeParse(win) { win.chrome = makeChrome(state, calls); }
  });
  const { window } = dom;
  const doc = window.document;
  const bc = doc.getElementById("bc");
  const commentsShadow = bc.attachShadow({ mode: "open" });
  commentsShadow.innerHTML = `<div id="contents"></div><div id="bottom">已到底</div>`;
  const contents = commentsShadow.getElementById("contents");
  const renderer = doc.createElement("bili-comment-renderer");
  const rs = renderer.attachShadow({ mode: "open" });
  rs.innerHTML = `<div id="user-info">绿</div><div id="content"><bili-rich-text></bili-rich-text></div><div id="footer">回复</div>`;
  const rich = rs.querySelector("bili-rich-text");
  const richShadow = rich.attachShadow({ mode: "open" });
  richShadow.innerHTML = `<span>总的来说，该方案具有重要意义。首先，它能够有效缩短候车时间；其次，夜班车方便了晚归的人；此外，这为公交线路优化提供了新思路。希望以上内容对你有所帮助。</span>`;
  contents.appendChild(renderer);

  window.eval(contentJs);
  await wait(1000);
  const badge = rs.querySelector(".cr-badge");
  console.log("shadow DOM badge:", badge && badge.textContent);
  assert.ok(badge, "badge inserted into shadow DOM comment renderer");
  assert.ok(badge.textContent.startsWith("AI 水军"), "AI template detected in shadow DOM: " + badge.textContent);
  assert.match(badge.style.cssText, /#f0edff|rgb\(240,\s*237,\s*255\)/i, "AI badge gets purple palette");
  // click -> tooltip
  badge.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  await wait(50);
  const host = doc.getElementById("cr-tooltip-host");
  assert.ok(host.shadowRoot.querySelector(".tt").classList.contains("show"));
  assert.equal(host.shadowRoot.querySelectorAll(".tt-chip").length, 4);
  window.close();
}

async function testOffline() {
  const state = { honestMode: false };
  const dom = new JSDOM(oldDomHtml(), {
    url: "https://www.bilibili.com/video/BVoffline",
    runScripts: "dangerously",
    pretendToBeVisual: true,
    beforeParse(win) {
      win.chrome = {
        storage: { local: { get(defaults, cb) { setTimeout(() => cb({ ...defaults, ...state }), 0); }, set() { return Promise.resolve(); } }, onChanged: { addListener() {} } },
        runtime: { async sendMessage() { return { ok: false, offline: true, error: "connect failed" }; } }
      };
    }
  });
  const { window } = dom;
  window.eval(contentJs);
  await wait(700);
  const badges = [...window.document.querySelectorAll(".cr-badge")];
  console.log("offline badges:", badges.map((b) => b.textContent));
  assert.ok(badges.length >= 1);
  assert.ok(badges.every((b) => b.textContent === "雷达离线"));
  window.close();
}

await testOldDom();
await testNewShadowDom();
await testOffline();
console.log("ALL EXTENSION SMOKE TESTS PASSED");
