import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import { JSDOM } from "jsdom";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const html = fs.readFileSync(path.join(__dirname, "..", "chuanradar", "demo.html"), "utf8");
// Start the local service first: python -m chuanradar --mode heuristic
const API = process.env.CHUANRADAR_API || "http://127.0.0.1:8765";
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
let fetchCalls = 0;
const dom = new JSDOM(html, {
  url: API + "/demo",
  runScripts: "dangerously",
  pretendToBeVisual: true,
  beforeParse(win) {
    win.fetch = async (input, init) => {
      fetchCalls += 1;
      const url = new URL(typeof input === "string" ? input : input.url, API + "/");
      return fetch(url, init);
    };
  }
});
const { window } = dom;
await wait(1200);
const doc = window.document;
const badges = [...doc.querySelectorAll(".badge:not(.loading)")];
console.log("demo badges:", badges.map((b) => b.textContent));
assert.equal(badges.length, 6, "all six demo comments scored");
assert.ok(doc.querySelector(".detail"), "first comment detail auto-opened");
console.log("demo detail:", doc.querySelector(".reason").textContent);
assert.equal(doc.querySelectorAll(".detail .score-row").length, 4);
assert.match(doc.querySelector("#statusText").textContent, /在线/);
// toggle honest mode: ads and AI >=80? ad 91 folds, ai 77 does not
const toggle = doc.querySelector("#honestToggle");
toggle.checked = true;
toggle.dispatchEvent(new window.Event("change", { bubbles: true }));
await wait(50);
const folded = [...doc.querySelectorAll(".comment.is-folded")];
console.log("folded comments:", folded.map((c) => c.dataset.id));
assert.ok(folded.some((c) => c.dataset.id === "c3"), "hard ad folded in honest mode");
assert.ok(!folded.some((c) => c.dataset.id === "c1"), "chuan comment never folded");
// expand
folded[0].querySelector(".fold-bar").click();
await wait(20);
assert.ok(!doc.querySelector('[data-id="c3"]').classList.contains("is-folded"), "manual expand works");
// toggle off
toggle.checked = false;
toggle.dispatchEvent(new window.Event("change", { bubbles: true }));
await wait(20);
assert.equal(doc.querySelectorAll(".comment.is-folded").length, 0);
// feedback button on auto-opened detail
const up = doc.querySelector(".detail .fb-btn");
up.click();
await wait(300);
console.log("demo feedback:", doc.querySelector(".detail .fb-msg").textContent);
assert.match(doc.querySelector(".detail .fb-msg").textContent, /已记录/);
console.log("fetch calls:", fetchCalls);
assert.ok(fetchCalls >= 3);
window.close();
console.log("DEMO PAGE SMOKE TEST PASSED");
