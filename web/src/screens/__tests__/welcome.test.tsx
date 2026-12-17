// @vitest-environment happy-dom
// QA pass 4: with people already in Haven (seeded or restored), Welcome does not open an
// empty "add someone" form, and Continue works at once.

import { afterEach, describe, expect, it, vi } from "vitest";
import { STATUS, button, click, fakeServer, member, mount, settle } from "../../test/harness";
import { Welcome } from "../Welcome";

afterEach(() => {
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
});

describe("Welcome with a family already there", () => {
  it("after the agreement, shows the people and an enabled Continue, no open form", async () => {
    let consented = false;
    fakeServer([member("m1", "Elena Rivera", "Me"), member("m2", "Rosa Delgado", "Mother")], (c) => {
      if (c.path === "/api/consent") return (consented = true), Response.json({ accepted: true });
      if (c.path === "/api/status") return Response.json({ ...STATUS, consent_accepted: consented, onboarding_done: false });
      return undefined;
    });
    const { el } = await mount(<Welcome onDone={() => {}} />, { ...STATUS, consent_accepted: false, onboarding_done: false });
    await click(button(el, "Get started"));
    await click(el.querySelector<HTMLInputElement>("input[type=checkbox]")!);
    await click(button(el, "Agree and continue"));
    await settle(300);
    expect(el.textContent).toContain("Rosa Delgado");
    expect(el.querySelector(".welcome-form")).toBeNull();
    const cont = [...el.querySelectorAll("button")].find((b) => /^Continue/.test(b.textContent ?? ""))!;
    expect(cont.disabled).toBe(false);
  });
});

describe("Model setup", () => {
  async function setup(ready: string[] = [], fail = false) {
    const onDone = vi.fn();
    const calls = fakeServer([member("m1", "Elena Rivera", "Me")], c => {
      if (c.path === "/api/models") {
        if (fail) return Response.json({}, { status: 500 });
        return Response.json([
          { role: "doctor", id: "large", name: "MedGemma 2 26B", size_gb: 27.7, recommended: true },
          { role: "doctor", id: "other", name: "MedGemma 2 E4B", size_gb: 6.2, recommended: false },
          { role: "specialist", id: "helper", name: "Specialist", size_gb: 0.6, recommended: true },
        ].map(m => ({ ...m, state: ready.includes(m.id) ? "ready" : "missing", progress: 0 })));
      }
      if (c.path.endsWith("/download")) {
        ready.push(c.path.split("/")[3]!);
        return Response.json({});
      }
      if (c.path === "/api/onboarding") return Response.json({ error: { code: "models_required", message: "Try again." } }, { status: 409 });
      return undefined;
    });
    const { el } = await mount(<Welcome onDone={onDone} />, { ...STATUS, ready: false, onboarding_done: false });
    return { el, onDone, writes: () => calls.filter(c => c.method !== "GET").map(c => c.path) };
  }

  it("offers one download, lists missing models and waits before opening records", async () => {
    const { el, writes } = await setup();
    expect(el.textContent).toContain("MedGemma 2 26B");
    expect(el.textContent).toContain("Specialist");
    expect(el.textContent).not.toMatch(/Mbps|Compact|Automatic|Continue|Skip|E4B/);
    expect(writes()).toEqual([]);
    await click(button(el, "Download"));
    await settle(350);
    expect(writes()).toEqual(["/api/models/large/download", "/api/models/helper/download"]);
    expect(el.textContent).toContain("Add your first records");
  });

  it("reuses another installed tier and downloads only the missing helper", async () => {
    const { el, writes } = await setup(["other"]);
    expect(el.textContent).not.toContain("MedGemma");
    await click(button(el, "Download"));
    expect(writes()).toEqual(["/api/models/helper/download"]);
  });

  it("skips setup when installed, handles a rejected finish and goes back to family", async () => {
    const { el, onDone, writes } = await setup(["other", "helper"]);
    await settle(350);
    expect(el.textContent).toContain("Add your first records");
    expect(el.textContent).toContain("Bring in a report");
    expect(writes()).toEqual([]);
    await click(button(el, "Skip for now"));
    expect(onDone).not.toHaveBeenCalled();
    expect(button(el, "Skip for now").disabled).toBe(false);
    await click(button(el, "Back"));
    expect(el.textContent).toContain("Elena");
  });

  it("offers a retry when the catalog is unreachable and starts no downloads", async () => {
    const { el, writes } = await setup([], true);
    await click(button(el, "Try again"));
    expect(writes()).toEqual([]);
    expect(el.textContent).not.toMatch(/Add your first records|Continue|Download/);
  });
});
