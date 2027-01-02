import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { PUBLIC_PAGES } from "@/lib/site";

import { PublicFrame } from "./frame";

afterEach(cleanup);

describe("what stands around a public page", () => {
  it("leads to every page that anyone may find", () => {
    render(<PublicFrame here="/film">A film</PublicFrame>);
    const footer = screen.getByRole("navigation", { name: "All pages" });
    const there = within(footer).getAllByRole("link").map((link) => link.getAttribute("href"));
    expect(there).toEqual(expect.arrayContaining([...PUBLIC_PAGES]));
  });

  it("marks the page you're on", () => {
    render(<PublicFrame here="/cv-designs">Designs</PublicFrame>);
    const header = screen.getByRole("navigation", { name: "Pages for any job search" });
    const current = within(header).getAllByRole("link").filter((link) => link.getAttribute("aria-current") === "page");
    expect(current.map((link) => link.textContent)).toEqual(["CV designs"]);
  });
});
