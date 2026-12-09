// Accessibility check with axe-core against the mock, light and dark.
//   VITE_MOCK=1 pnpm exec vite --port 5181 &   then   node scripts/a11y.mjs
import { readFileSync, existsSync, readdirSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright";

const BASE = process.env.HAVEN_WEB ?? "http://127.0.0.1:5181";
const axe = readFileSync(new URL("../node_modules/axe-core/axe.min.js", import.meta.url), "utf8");
function exe() {
  if (process.env.PW_CHROMIUM) return process.env.PW_CHROMIUM;
  const dir = join(homedir(), "Library/Caches/ms-playwright");
  if (!existsSync(dir)) return undefined;
  for (const s of readdirSync(dir).filter((d) => d.startsWith("chromium_headless_shell-")).sort().reverse()) {
    const p = join(dir, s, "chrome-headless-shell-mac-arm64/chrome-headless-shell");
    if (existsSync(p)) return p;
  }
}
const PAGES = [
  ["fresh", "#/"], ["full", "#/today"], ["full", "#/ask/c_cough"], ["full", "#/health?member=m_maya"],
  ["full", "#/health/13457-7?member=m_maya"], ["full", "#/family"], ["full", "#/family/m_nani"], ["full", "#/records"],
  ["full", "#/medicines"], ["full", "#/visits/v_maya"], ["full", "#/add"], ["full", "#/add/review/i_review"], ["full", "#/add/review/i_photo"],
  ["full", "#/settings/privacy"], ["full", "#/settings/advanced"],
  ["full", "#/today", async (p) => { await p.locator("button.sidebar-add").click(); }],
  ["full", "#/medicines?member=m_anika", async (p) => { await p.getByRole("button", { name: "Add a medicine" }).first().click(); }],
  ["full", "#/health?member=m_maya&kind=vital", async (p) => { await p.getByRole("button", { name: "Add a measurement" }).first().click(); }],
];
const b = await chromium.launch({ executablePath: exe() });
let total = 0;
for (const scheme of ["light", "dark"]) {
  for (const [scenario, hash, act] of PAGES) {
    const ctx = await b.newContext({ viewport: { width: 1280, height: 820 }, colorScheme: scheme, reducedMotion: "reduce" });
    const p = await ctx.newPage();
    await p.goto(`${BASE}/?mock=${scenario}&fast${hash}`);
    await p.waitForSelector(".frame, .welcome");
    await p.waitForTimeout(800);
    if (act) {
      await act(p);
      await p.waitForTimeout(400);
    }
    await p.addScriptTag({ content: axe });
    const res = await p.evaluate(async () => {
      // @ts-ignore
      const r = await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21aa"] });
      return r.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.slice(0, 3).map((n) => n.target.join(" ") + " " + (n.failureSummary ?? "").split("\n")[1]).join(" | ")}`);
    });
    total += res.length;
    if (res.length) console.log(`${scheme} ${hash}\n  ` + res.join("\n  "));
    await ctx.close();
  }
}
await b.close();
console.log(total ? `${total} violations` : "No axe violations");
