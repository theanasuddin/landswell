import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { OtherSites } from "./other-sites";

const { me } = vi.hoisted(() => ({
  me: { data: undefined as { preferences: { job_titles: string[]; locations: string[] } } | undefined },
}));
vi.mock("@/lib/api/queries", () => ({ useMe: () => me }));

afterEach(() => {
  cleanup();
  me.data = undefined;
});

const words = () => screen.getByLabelText<HTMLInputElement>("Words");
const town = () => screen.getByLabelText<HTMLInputElement>("Town");
const duunitori = () => screen.getByRole<HTMLAnchorElement>("link", { name: /^Duunitori/ }).href;

describe("the same search on other sites", () => {
  it("begins with the search on the page, or else with the work someone wants", () => {
    me.data = { preferences: { job_titles: ["Backend Developer"], locations: ["Remote", "Tampere"] } };
    const { rerender } = render(<OtherSites words="" />);
    expect(duunitori()).toBe("https://duunitori.fi/tyopaikat?haku=Backend+Developer&alue=tampere");
    rerender(<OtherSites words="kotlin " />);
    expect(duunitori()).toBe("https://duunitori.fi/tyopaikat?haku=kotlin&alue=tampere");
  });

  it("goes by what someone types, until the search on the page changes", () => {
    const { rerender } = render(<OtherSites words="kotlin" />);
    fireEvent.change(words(), { target: { value: "data engineer" } });
    fireEvent.change(town(), { target: { value: "Oulu" } });
    expect(duunitori()).toBe("https://duunitori.fi/tyopaikat?haku=data+engineer&alue=oulu");
    fireEvent.change(town(), { target: { value: "" } });
    expect(duunitori()).toBe("https://duunitori.fi/tyopaikat?haku=data+engineer");
    rerender(<OtherSites words="rust" />);
    expect(words().value).toBe("rust");
  });

  it("opens each site in a new tab and doesn't say where from", () => {
    render(<OtherSites words="kotlin" />);
    const links = screen.getAllByRole("link", { name: /opens in a new tab/ });
    expect(links).toHaveLength(12);
    for (const link of links) {
      expect(link.getAttribute("target")).toBe("_blank");
      expect(link.getAttribute("rel")).toContain("noreferrer");
    }
  });

  it("says how a job comes back here", () => {
    const { rerender } = render(<OtherSites words="" />);
    expect(screen.getByRole("link", { name: "bring its ad here" }).getAttribute("href")).toBe("/jobs/add");
    rerender(<OtherSites words="" onAddPage />);
    expect(screen.queryByRole("link", { name: "bring its ad here" })).toBeNull();
  });
});
