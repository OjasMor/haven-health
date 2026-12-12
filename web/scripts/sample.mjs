// The model-free tour, using the real encrypted fixture, HTTP server and bundled UI.
import assert from "node:assert/strict";
import { launch } from "./browser.mjs";
import { violations } from "./accessibility.mjs";

const { REVIEW_PORT, REVIEW_TOKEN } = process.env;
assert(REVIEW_TOKEN && /^\d+$/.test(REVIEW_PORT), "Run make test-review");
const origin = "http://127.0.0.1:" + REVIEW_PORT;
const browser = await launch();
try {
  const p = await browser.newPage({ reducedMotion: "reduce", viewport: { width: 1240, height: 840 } });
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
  const accept = button("Agree and continue");
  assert.equal(await accept.isDisabled(), true);
  await p.getByRole("checkbox").check();
  await accept.click();
  await $(".sample-stops a").last().waitFor();
  assert.equal(await $(".sample-stops a").count(), 3);
  assert.deepEqual(await violations(p), []);
  assert.equal(await $(".sidebar-add, .sidebar a[href='#/settings'], input[type=file]").count(), 0);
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
  for (const path of ["add", "settings", "ask"]) {
    await p.evaluate(section => { window.location.hash = "/" + section; }, path);
    await p.waitForFunction(() => document.querySelector(".sample-stops") && !document.querySelector("input[type=file]"));
  }
  assert.deepEqual(errors, []);
  console.log("Passed the offline sample tour, consent, real history, highlighted report and visit selection.");
} finally {
  await browser.close();
}
