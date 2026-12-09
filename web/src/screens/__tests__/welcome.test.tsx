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
