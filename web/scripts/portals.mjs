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
  let manualChecks = 0;
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", route => {
    if (new URL(route.request().url()).origin !== origin) {
      errors.push("Off-device request");
      return route.abort();
    }
    const req = route.request();
    if (req.method() === "POST" && req.url().endsWith("/river") && req.postDataJSON().action === "sync") {
      manualChecks++;
    }
    return route.continue();
  });
  // Simulate the system sign-in window. Never pass the shell secret, login
  // URL or returned code to the embedded page, even in this test.
  const native = async payload => {
    const response = await page.request.post(origin + "/api/portals/native", {
      headers: { "X-Haven-Token": REVIEW_TOKEN, "X-Haven-Shell": process.env.REVIEW_SHELL },
      data: payload,
    });
    assert.equal(response.status(), 200);
    return response.json();
  };
  const bridge = [];
  await page.exposeFunction("signInTest", async msg => {
    if (msg.type !== "portalSignIn") return false;
    assert.deepEqual(Object.keys(msg).sort(), ["nonce", "type"]);
    const { nonce } = msg;
    const { url, redirect } = await native({ nonce, action: "launch" });
    const query = new URL(url).searchParams;
    assert.equal(redirect, "https://connect.example.org/callback/river");
    assert.equal(query.get("redirect_uri"), redirect);
    assert.match(query.get("scope"), /offline_access/);
    await native({ nonce, action: "complete",
      callback: redirect + "?code=sample-test&state=" + query.get("state") });
    bridge.push(nonce);
    return true;
  });
  await page.addInitScript(() => Object.defineProperty(window, "webkit", { value: {
    messageHandlers: { haven: { postMessage: message => window.signInTest(message) } },
  } }));
  await page.goto(origin + "/?token=" + REVIEW_TOKEN + "#/add");
  const portal = page.locator(".portal");
  await portal.getByText(/Secure sign-in needs/).waitFor();
  assert.equal(await button("Sign in with provider").count(), 0);
  await page.addInitScript(() => Object.defineProperty(window, "havenShell", { value: { portalSignIn: true } }));
  await page.reload();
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
  // Complete a check outside the page, like the Mac's background worker.
  // Returning to the open card should only read local status.
  const [member] = await page.evaluate(() => fetch("./api/members").then(r => r.json()));
  const background = await page.request.post(origin + "/api/portals/" + member.id + "/river", {
    headers: { "X-Haven-Token": REVIEW_TOKEN }, data: { action: "sync" },
  });
  assert.equal(background.status(), 200);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await portal.getByText(/0 new results/).waitFor();
  assert.equal(manualChecks, 0);
  await button("Check now").click();
  await button("Check now").waitFor();
  assert.equal(manualChecks, 1);
  await button("Disconnect").click();
  await button("Remove access").click();
  await automatic.waitFor();
  assert.equal((await records()).length, 1);
  assert.equal(bridge.length, 1);
  assert.deepEqual(errors, []);
  console.log("Passed provider consent, patient confirmation, sync, duplicate check and disconnect.");
} finally {
  await browser.close();
}
