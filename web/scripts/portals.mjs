// The same interface and API as the Mac app. All data comes from review.py.
import assert from "node:assert/strict";
import { launch } from "./browser.mjs";
import { violations } from "./accessibility.mjs";

const { REVIEW_PORT, REVIEW_TOKEN, PORTAL_SHOTS } = process.env;
assert(REVIEW_TOKEN && /^\d+$/.test(REVIEW_PORT), "Run make test-review");
const origin = "http://127.0.0.1:" + REVIEW_PORT;
const browser = await launch();
try {
  const page = await browser.newPage({ reducedMotion: "reduce", viewport: { width: 1280, height: 920 } });
  page.setDefaultTimeout(8000);
  const button = name => page.getByRole("button", { name, exact: true });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", route => {
    if (new URL(route.request().url()).origin !== origin) {
      errors.push("Off-device request");
      return route.abort();
    }
    return route.continue();
  });
  await page.addInitScript(() => Object.defineProperty(window, "webkit", { value: {
    messageHandlers: { haven: { postMessage: async () => ({}) } },
  } }));
  await page.goto(origin + "/?token=" + REVIEW_TOKEN + "#/add");
  const portal = page.locator(".portal");
  const automatic = portal.getByRole("checkbox");
  await automatic.waitFor();
  assert.equal(await automatic.isChecked(), false);
  assert.ok(await button("Sign in with provider").isDisabled());
  await automatic.check();
  assert.ok(await button("Sign in with provider").isEnabled());
  await button("Sign in with provider").click();
  await page.locator(".patient-match").waitFor();
  assert.deepEqual(await violations(page), []);
  const records = () => page.evaluate(() => fetch("./api/records").then(r => r.json()).then(data => data.items));
  assert.equal((await records()).length, 0);
  if (PORTAL_SHOTS) {
    await portal.evaluate(el => el.scrollIntoView({ block: "center" }));
    await page.screenshot({ path: PORTAL_SHOTS + "/17-Confirm.png" });
  }
  await button("Same person, import labs").click();
  await button("Check now").waitFor();
  assert.match(await portal.innerText(), /1 new result/);
  assert.match(await portal.innerText(), /provider returned a warning/);
  assert.doesNotMatch(await portal.innerText(), /skipped/);
  assert.equal((await records()).length, 1);
  if (PORTAL_SHOTS) await page.screenshot({ path: PORTAL_SHOTS + "/18-Connected.png" });
  await button("Check now").click();
  await portal.getByText(/0 new results/).waitFor();
  await button("Disconnect").click();
  await button("Remove access").click();
  await automatic.waitFor();
  assert.equal((await records()).length, 1);
  assert.deepEqual(errors, []);
  console.log("Passed provider consent, patient confirmation, sync, duplicate check and disconnect.");
} finally {
  await browser.close();
}
