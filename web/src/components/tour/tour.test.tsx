import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { stopsFor } from "./stops";
import { TourProvider, useTour } from "./tour-context";
import { TourOffer } from "./tour-offer";

const mocks = vi.hoisted(() => ({
  path: "/today",
  push: vi.fn(),
  replace: vi.fn(),
  endOffers: vi.fn(),
  me: { toured: false, preferences: { job_titles: ["Backend Developer"], locations: ["Tampere"] } },
  profile: { items: [{}], skills: [{}] } as { items: object[]; skills: object[] },
  inDemo: false,
}));
const router = { push: mocks.push, replace: mocks.replace, prefetch: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => mocks.path }));
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: () => mocks.inDemo }));
vi.mock("@/lib/api/queries", () => ({
  useMe: () => ({ data: mocks.me }),
  useProfile: () => ({ data: mocks.profile }),
  useEndTourOffers: () => ({ mutate: mocks.endOffers }),
}));

beforeEach(() => {
  Object.assign(mocks, { path: "/today", inDemo: false, profile: { items: [{}], skills: [{}] } });
  mocks.me.toured = false;
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const app = (
  <TourProvider>
    <TourOffer />
    <Again />
  </TourProvider>
);
function Again() {
  return <button onClick={useTour().start}>Again</button>;
}
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

describe("the tour", () => {
  it("goes from stop to stop, each on its page", async () => {
    const { rerender } = render(app);
    press("Show me around");
    for (const [index, stop] of stopsFor(true).entries()) {
      expect(await screen.findByRole("dialog", { name: stop.title })).toBeTruthy();
      expect(screen.getByText(`${index + 1} of 6`)).toBeTruthy();
      if (stop.path !== mocks.path) {
        expect(mocks.replace).toHaveBeenLastCalledWith(stop.path);
        mocks.path = stop.path;
        rerender(app);
      }
      press(index < 5 ? "Next" : "Done");
    }
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(mocks.replace).toHaveBeenLastCalledWith("/today");
    // Nothing else to go back to than where they came from.
    expect(mocks.push).not.toHaveBeenCalled();
  });

  it("goes back, and on with the arrow keys", async () => {
    render(app);
    press("Show me around");
    const card = await screen.findByRole("dialog");
    expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
    fireEvent.keyDown(card, { key: "ArrowRight" });
    expect(screen.getByText("2 of 6")).toBeTruthy();
    press("Back");
    expect(screen.getByText("1 of 6")).toBeTruthy();
    fireEvent.keyDown(card, { key: "ArrowLeft" });
    expect(screen.getByText("1 of 6")).toBeTruthy();
  });

  it("ends with Escape, with the cross and with the browser's back button", async () => {
    render(app);
    const ways = [
      () => fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" }),
      () => press("End the tour"),
      () => fireEvent.popState(window),
    ];
    for (const end of ways) {
      fireEvent.click(screen.getByText("Again"));
      await screen.findByRole("dialog");
      end();
      expect(screen.queryByRole("dialog")).toBeNull();
    }
  });

  it("begins on Today, wherever someone is", async () => {
    mocks.path = "/jobs/12";
    render(app);
    press("Again");
    expect(mocks.push).toHaveBeenCalledWith("/today");
    await screen.findByRole("dialog");
  });

  it("leads someone without a CV to the place for it, and promises nothing that isn't there yet", async () => {
    mocks.profile = { items: [], skills: [] };
    render(app);
    press("Show me around");
    expect((await screen.findByRole("dialog")).textContent).toContain("Once your CV is in");
    for (let stop = 1; stop < 6; stop++) press("Next");
    press("Start with your CV");
    expect(mocks.replace).toHaveBeenLastCalledWith("/documents#upload");
  });
});

describe("the offer on Today", () => {
  it("goes away for good with either answer", async () => {
    render(app);
    press("No, thanks");
    expect(mocks.endOffers).toHaveBeenCalledTimes(1);
    press("Show me around");
    expect(mocks.endOffers).toHaveBeenCalledTimes(2);
    await screen.findByRole("dialog");
  });

  it("isn't there for someone who has answered", () => {
    mocks.me.toured = true;
    render(app);
    expect(screen.queryByText("Want to see what's where?")).toBeNull();
  });

  it("isn't noted in the demo, where nobody gets one", async () => {
    mocks.inDemo = true;
    render(app);
    press("Again");
    await screen.findByRole("dialog");
    expect(mocks.endOffers).not.toHaveBeenCalled();
  });
});
