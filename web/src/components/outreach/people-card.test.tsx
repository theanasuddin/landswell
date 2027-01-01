import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { Person } from "@/lib/api/client";

import { PeopleCard } from "./people-card";

const { people, save, forget } = vi.hoisted(() => ({ people: vi.fn<() => unknown>(), save: vi.fn(), forget: vi.fn() }));
const action = vi.hoisted(() => (mutate: unknown) => ({ mutate, reset: vi.fn(), isPending: false, error: null }));
vi.mock("@/lib/api/outreach", () => ({
  usePeople: () => ({ data: people(), error: null, refetch: vi.fn() }),
  useSavePerson: () => action(save),
  useForgetPerson: () => action(forget),
}));

const NEEA: Person = {
  id: "p1", name: "Neea Turunen", role: "Team lead", email: "neea@kaarnavene.example", phone: "+358 40 000 0000", note: null,
  source: "own", is_in_the_ad: false, takes_applications: false, wrote_at: null,
};
const show = (...known: Person[]) => {
  people.mockReturnValue(known);
  render(<PeopleCard employerKey="kaarnavene" />);
};
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

it("adds someone with a name or an address", () => {
  show();
  press("Add someone");
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Save" });
  expect(button.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/^What they do there/), { target: { value: "Recruiter" } });
  expect(button.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/^Email address/), { target: { value: " jobs@kaarnavene.example " } });
  fireEvent.click(button);
  expect(save.mock.lastCall![0]).toEqual({
    id: undefined, name: null, role: "Recruiter", email: "jobs@kaarnavene.example", phone: null, note: null,
  });
});

it("changes what's there, and keeps the rest", () => {
  show(NEEA);
  expect(screen.getByRole("link", { name: "+358 40 000 0000" }).getAttribute("href")).toBe("tel:+358400000000");
  press("Change Neea Turunen");
  fireEvent.change(screen.getByLabelText(/^Your note/), { target: { value: "Met in May" } });
  press("Save");
  const { name, role, email, phone } = NEEA;
  expect(save.mock.lastCall![0]).toEqual({ id: "p1", name, role, email, phone, note: "Met in May" });
});

it("deletes someone after asking", () => {
  show(NEEA);
  press("Delete Neea Turunen");
  expect(screen.getByRole("dialog", { name: "Delete Neea Turunen?" })).toBeTruthy();
  press("Delete");
  expect(forget.mock.lastCall![0]).toBe("p1");
});
