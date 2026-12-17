// @vitest-environment happy-dom
// "How to get your records": every source checked against its company's help pages
// (December 2026, links in docs/sources.md). Plain words, the file you end up with, numbered
// steps, and the one thing that most often goes wrong.
import { afterEach, describe, expect, it, vi } from "vitest";
import { GUIDES } from "../../lib/guides";
import { button, click, fakeServer, member, mount, settle, type } from "../../test/harness";
import { SourceGuides } from "../AddRecord";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("how to get your records", () => {
  it("gives every source a file, steps and the usual pitfall, in plain words", () => {
    expect(GUIDES.map((g) => g.id)).toEqual(["apple-health", "android", "lab-csv", "lab-hl7", "mychart", "athena", "oracle", "ecw", "fmh", "nextgen", "meditech", "va", "quest", "labcorp", "kaiser", "imaging", "paper", "ucsf", "stanford", "sutter"]);
    for (const g of GUIDES) {
      expect(g.gets.length, g.id).toBeGreaterThan(10);
      expect(g.steps.length, g.id).toBeGreaterThanOrEqual(3);
      expect(g.pitfall.length, g.id).toBeGreaterThan(20);
      const text = [g.title, g.short, g.gets, g.pitfall, ...g.steps, ...g.notes].join(" ");
      expect(text, g.id).not.toMatch(/[—–]/); // no long dashes in the interface
    }
    // Apple Health keeps one step per drawing (AppleHealthStep draws six).
    expect(GUIDES[0]!.steps).toHaveLength(6);
  });

  it("looks up regional aliases, hospitals and file types across the whole directory", async () => {
    fakeServer([member("m1", "Maya Rivera", "Me")], () => undefined);
    const { el } = await mount(<SourceGuides />);
    const search = el.querySelector<HTMLInputElement>("#guide-search")!;
    expect(el.querySelectorAll(".guide-tile")).toHaveLength(6);
    await click(button(el, /Show all/));
    expect(el.querySelectorAll("img.source-mark")).toHaveLength(16);
    for (const [query, title] of [["KP NCAL", "Kaiser"], ["Kaiser Northern California", "Kaiser"], ["Palo Alto", "Stanford"], ["UCSF", "UCSF"], ["PDF", "Paper"], ["epic", "MyChart"]] as const) {
      await type(search, query);
      expect(el.querySelector(".guide-tiles")?.textContent).toContain(title);
    }
    await type(search, "unknown hospital");
    expect(el.textContent).toContain("No matching guide");
  });

  it("checks sign-in only on request and keeps the ZIP route open during a Kaiser outage", async () => {
    const me = member("m1", "Maya Rivera", "Me");
    const postMessage = vi.fn();
    vi.stubGlobal("webkit", { messageHandlers: { haven: { postMessage } } });
    vi.stubGlobal("havenShell", { portalSignIn: true });
    const calls = fakeServer([me], c => {
      if (c.path === "/api/portals/m1") return Response.json({ portals: [{
        id: "example", name: "Kaiser Permanente Northern California", host: "fhir.kp.org",
        native_callback: true, offline: true, device_registration: true,
      }] });
      if (c.path === "/api/portals/m1/example") return Response.json({
        error: { code: "portal_unavailable", message: "Kaiser is unavailable." },
      }, { status: 409 });
      return undefined;
    });
    const { el } = await mount(<SourceGuides member={me} />);
    await type(el.querySelector<HTMLInputElement>("#guide-search")!, "kp ncal");
    await click(button(el, "Connect"));
    expect(button(el, "Sign in with provider").disabled).toBe(true);
    expect(calls.some(c => c.method === "POST")).toBe(false);
    await click(el.querySelector<HTMLInputElement>(".portal input")!);
    await click(button(el, "Sign in with provider"));
    await settle(50);
    expect(calls.find(c => c.method === "POST")?.body).toMatchObject({
      action: "start", background: true, check_availability: true,
    });
    expect(el.textContent).toContain("Retry sign-in");
    expect(postMessage).not.toHaveBeenCalled();
    await click(button(el, "Import Kaiser ZIP"));
    expect(document.body.textContent).toContain("Copy address");
    expect(document.body.textContent).toContain("Choose files");
  });

  it("distinguishes the Android preview from Google’s backup", async () => {
    fakeServer([member("m1", "Maya Rivera", "Me")], () => undefined);
    const { el } = await mount(<SourceGuides />);
    await click(button(el, /Android/));
    const text = document.body.textContent;
    expect(text).toContain("source preview");
    expect(text).toContain("Health Connect backup leaves out medical records");
    expect(text).toContain("Keep the code separate");
    expect(text).toContain("Haven.zip");
    expect(text).toContain("Download a PDF or FHIR report");
  });

  it("says the same thing about passwords for Kaiser and MyChart, and never to unzip", () => {
    const kp = GUIDES.find((g) => g.id === "kaiser")!;
    const mc = GUIDES.find((g) => g.id === "mychart")!;
    for (const g of [kp, mc]) {
      expect(g.steps.join(" ")).toContain("either choice is fine: if");
      expect(g.steps.at(-1)).toBe("Drop the .zip here as it is. Do not unzip it first.");
    }
    expect(kp.gets).toContain("HealthSummary_Mar_14_2026.zip");
  });

  it("shows the file, the steps and what to do when it goes wrong", async () => {
    fakeServer([member("m1", "Maya Rivera", "Me")], () => undefined);
    const { el } = await mount(<SourceGuides />);
    await click(button(el, /Kaiser Permanente/));
    const sheet = document.body;
    expect(sheet.textContent).toContain("From Kaiser Permanente");
    expect(sheet.textContent).toContain("If it goes wrong");
    expect(sheet.textContent).toContain("The file name has only a date");
    expect(sheet.textContent).toContain("Checked against each company's help pages in December 2026.");
  });
});
