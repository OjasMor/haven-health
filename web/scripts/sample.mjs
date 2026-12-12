// The model-free tour, using the real encrypted fixture, HTTP server and bundled UI.
import assert from "node:assert/strict";
import { launch } from "./browser.mjs";
import { violations } from "./accessibility.mjs";

const { REVIEW_PORT, REVIEW_TOKEN } = process.env;
assert(REVIEW_TOKEN && /^\d+$/.test(REVIEW_PORT), "Run make test-review");
const origin = "http://127.0.0.1:" + REVIEW_PORT;
const browser = await launch();
try {
  const context = await browser.newContext({ reducedMotion: "reduce", viewport: { width: 1240, height: 840 } });
  const p = await context.newPage();
  p.setDefaultTimeout(8000);
  const errors = [];
  p.on("pageerror", error => errors.push(error.message));
  await p.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) {
      errors.push("Unexpected network request to " + url.origin);
      return route.abort();
    }
    return route.continue();
  });
  const $ = selector => p.locator(selector);
  const button = name => p.getByRole("button", { name, exact: true });
  const tour = () => $(".sample-notice a").click();
  await p.goto(origin + "/?token=" + REVIEW_TOKEN);
  await p.getByRole("heading", { name: "Meet the Rivera family" }).waitFor();
  // Two vaults on different loopback ports in one cookie jar must stay independent.
  const { NEIGHBOR_PORT, NEIGHBOR_TOKEN } = process.env;
  if (NEIGHBOR_PORT && NEIGHBOR_TOKEN) {
    const other = await p.context().newPage();
    const neighbor = "http://127.0.0.1:" + NEIGHBOR_PORT;
    assert.deepEqual(await p.context().cookies(neighbor + "/"), []);
    await other.goto(neighbor + "/?token=" + NEIGHBOR_TOKEN);
    await other.getByRole("button", { name: "Get started", exact: true }).waitFor();
    const root = new URL(p.url()).pathname, otherRoot = new URL(other.url()).pathname;
    assert.notEqual(root, otherRoot);
    const status = page => page.evaluate(() => fetch("./api/status").then(r => r.json()));
    assert.equal((await status(other)).sample, false);
    assert.equal((await status(p)).sample, true);
    assert.equal((await p.request.get(neighbor + root + "api/status")).status(), 401);
    assert.equal((await other.request.get(origin + otherRoot + "api/status")).status(), 401);
    assert.deepEqual(await p.context().cookies(origin + "/api/status"), []);
    await p.reload();
    await p.getByRole("heading", { name: "Meet the Rivera family" }).waitFor();
    await other.close();
  }
  const accept = button("Agree and continue");
  assert.equal(await accept.isDisabled(), true);
  await p.getByRole("checkbox").check();
  await accept.click();
  await $(".sample-stops a").last().waitFor();
  assert.equal(await $(".sample-stops a").count(), 3);
  assert.deepEqual(await violations(p), []);
  assert.equal(await $(".sidebar-add, .sidebar a[href='#/settings'], input[type=file]").count(), 0);
  // A real saved comparison, no model download or personal data required.
  await $(".sample-stops button").click();
  const date = p.getByRole("combobox", { name: "Test date to inspect" });
  await date.waitFor();
  assert.equal(await date.inputValue(), "2026-08-06");
  assert.equal(await $(".evidence-plot").count(), 2);
  assert.equal(await $(".evidence-plot .chart-line").count(), 2);
  assert.match(await $(".evidence-box").innerText(), /10 readings · 5 dates/);
  assert.match(await $(".answer .md").innerText(), /Both readings fell .*July 19, 2025, then rose/);
  assert.equal(await $("input[type=file], .ask-bottom textarea").count(), 0);
  assert(!new URL(p.url()).hash.match(/ferritin|hemoglobin|reading|2026/i));
  assert.deepEqual(await violations(p), []);
  await button("Earlier test date").focus();
  await p.keyboard.press("Enter");
  await p.keyboard.press("Enter");
  assert.equal(await date.inputValue(), "2025-07-19");
  assert.equal(await $(".evidence-reading .flagged").count(), 2);
  assert.match(await $(".evidence-reading").first().innerText(), /11 ng\/mL/);
  await $(".evidence-reading").first().click();
  await $(".record-view").waitFor();
  assert.match(await $(".record-view").innerText(), /July 19, 2025/);
  assert.equal(await button("Ask about this").count(), 0);
  await p.keyboard.press("Escape");
  await p.reload();
  await date.waitFor();
  assert.equal(await date.inputValue(), "2026-08-06");
  await button("Save these questions to a visit").click();
  const visit = p.getByRole("dialog");
  await visit.waitFor();
  assert.match(await visit.innerText(), /Elena Rivera/);
  assert.equal(await visit.locator("textarea").count(), 2);
  await visit.getByRole("combobox").selectOption("");
  await button("Create visit and save").click();
  await p.getByText("Saved to a visit", { exact: true }).waitFor();
  await tour();
  await $(".sample-stops a").first().click();
  await $(".hd-history .link-cell").first().waitFor();
  assert.equal(await $(".hd-history .link-cell").count(), 5);
  assert.match(await $(".hd-head").innerText(), /Ferritin/);
  await tour();
  await $(".sample-stops a").nth(1).click();
  await $(".hd-history .link-cell").first().click();
  await button("Open page 2 of the original").click();
  await $(".viewer-mark").waitFor();
  assert.match(await $(".viewer-text-body").innerText(), /Hemoglobin A1c/);
  await p.keyboard.press("Escape");
  await p.keyboard.press("Escape");
  await tour();
  await $(".sample-stops a").last().click();
  await $(".review-cols input").first().check();
  await button("Prepare a report").click();
  await p.getByRole("dialog").waitFor();
  await p.keyboard.press("Escape");
  await p.setViewportSize({ width: 375, height: 740 });
  await tour();
  await $(".sample-stops").waitFor();
  await p.emulateMedia({ colorScheme: "dark" });
  await p.reload();
  await $(".sample-stops a").last().waitFor();
  assert.deepEqual(await violations(p), []);
  assert.equal(await p.evaluate(() => document.querySelector(".main").scrollWidth > window.innerWidth), false);
  await $(".sample-stops button").click();
  await date.waitFor();
  await date.selectOption("2025-07-19");
  assert.equal(await $(".evidence-reading .flagged").count(), 2);
  assert.deepEqual(await violations(p), []);
  assert.equal(await $(".answer-evidence").evaluate(e => e.scrollWidth > e.clientWidth), false);
  await tour();
  for (const path of ["add", "settings"]) {
    await p.evaluate(section => { window.location.hash = "/" + section; }, path);
    await p.waitForFunction(() => document.querySelector(".sample-stops") && !document.querySelector("input[type=file]"));
  }
  assert.deepEqual(errors, []);
  // Simulate an app update removing a lazy chunk between two clicks.
  // The failure must be recoverable and never expose a URL or patient name.
  const stale = await context.newPage();
  stale.setDefaultTimeout(8000);
  let blocked = 0;
  await stale.route("**/assets/Health-*.js", route => {
    blocked++;
    return route.fulfill({ status: 404, contentType: "text/plain", body: "Missing",
      headers: { "Cache-Control": "no-store" } });
  }, { times: 1 });
  await stale.goto(origin + new URL(p.url()).pathname + "#/sample");
  await stale.locator(".sample-stops a").first().click();
  const warning = stale.getByRole("alert").filter({ hasText: "Haven couldn’t open this screen" });
  await warning.waitFor();
  assert.equal(blocked, 1);
  assert.doesNotMatch(await warning.innerText(), /_haven|http|Rivera|Ferritin/i);
  await warning.getByRole("button", { name: "Reload Haven" }).click();
  await stale.locator(".hd-history .link-cell").first().waitFor();
  await stale.close();
  console.log("Passed the offline tour, chart and reload, source lookup, visit questions, history and highlighted report.");
} finally {
  await browser.close();
}
