import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Pack, Sheet, SheetPage } from "@/lib/api/client";
import { aPack } from "@/lib/attachments.fixture";

import { NewSheetDialog } from "./new-sheet";
import { SheetView } from "./sheet-view";
import { SheetsSection } from "./sheets-section";

type Options = { onSuccess?: (page: unknown) => void };
const { action, hooks, router, data } = vi.hoisted(() => {
  const action = () => ({
    mutate: vi.fn<(said?: unknown, options?: Options) => void>(), reset: vi.fn(), isPending: false, error: null as unknown,
  });
  return {
    action,
    hooks: { make: action(), save: action(), remove: action(), download: action() },
    router: { push: vi.fn(), replace: vi.fn() },
    data: { sheets: {} as unknown, sheet: {} as unknown, pages: {} as unknown, pack: undefined as unknown },
  };
});
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/documents" }));
vi.mock("@/lib/api/sheets", () => ({
  useSheets: () => ({ data: data.sheets, error: null }),
  useSheet: () => ({ data: data.sheet, error: null }),
  useSheetPages: () => ({ data: data.pages, error: null, isFetching: false }),
  useMakeSheet: () => hooks.make,
  useSaveSheet: () => hooks.save,
  useDeleteSheet: () => hooks.remove,
  useDownloadSheet: () => hooks.download,
}));
vi.mock("@/lib/api/attachments", () => ({ usePack: () => ({ data: data.pack }) }));

const LIST: Sheet = {
  id: "s", kind: "references", title: null, label: "References", name: "Mira-Lind-References", made_for: null,
  is_empty: false, says: "1 person", updated_at: "2027-01-01T10:00:00Z",
};
const AKSEL = {
  name: "Aksel Rannik", role: "Harbour master", company: null, knows: "", email: "aksel@randkivi.example", phone: null, agreed: true,
};
const page = (more: Partial<SheetPage> = {}): SheetPage => ({
  ...LIST, content: { kind: "references", people: [AKSEL] }, to_pick: [], ...more,
});
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const type = (name: string, value: string) =>
  fireEvent.change(screen.getByLabelText(new RegExp(`^${name}`)), { target: { value } });
const sent = () => hooks.save.mutate.mock.lastCall?.[0];
/** A press on a menu's button needs more than a click here. */
async function pick(menu: string, item: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: menu }), { key: "Enter" });
  fireEvent.click(await screen.findByRole("menuitem", { name: item }));
}

beforeEach(() => {
  for (const key of Object.keys(hooks) as (keyof typeof hooks)[]) hooks[key] = action();
  const starts = [{ title: "Research plan", headings: ["Background"] }, { title: "Short bio", headings: [] }];
  Object.assign(data, {
    sheets: { items: [LIST], at_most: 30, starts }, sheet: page(), pages: { pages: ["aa"], left_out: [] }, pack: undefined,
  });
  vi.clearAllMocks();
});
afterEach(cleanup);

describe("a list of references", () => {
  it("is saved once everyone on it has a name", async () => {
    render(<SheetView id="s" />);
    expect(screen.getByRole("heading", { level: 1, name: "References" })).toBeTruthy();
    press("Add another person");
    const [, second] = within(screen.getByRole("list", { name: "People" })).getAllByRole("listitem");
    press("Save changes");
    expect(within(second).getByText("Say who it is.")).toBeTruthy();
    expect(hooks.save.mutate).not.toHaveBeenCalled();
    fireEvent.change(within(second).getByLabelText("Name"), { target: { value: " Satu Vuorela " } });
    press("Save changes");
    const nobodyElse = { role: null, company: null, knows: "", email: null, phone: null, agreed: false };
    expect(sent()).toEqual({
      title: null, content: { kind: "references", people: [AKSEL, { name: "Satu Vuorela", ...nobodyElse }] },
    });
    act(() => hooks.save.mutate.mock.lastCall![1]!.onSuccess!(page()));
    expect(screen.getByText("Saved")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Save to see your changes" })).toBeNull();
  });

  it("can be sorted, and put back the way it was", async () => {
    const satu = { ...AKSEL, name: "Satu Vuorela" };
    data.sheet = page({ content: { kind: "references", people: [AKSEL, satu] } });
    render(<SheetView id="s" />);
    const names = () => screen.getAllByRole("heading", { level: 3 }).map((each) => each.textContent);
    await pick("More for Satu Vuorela", "Move up");
    await waitFor(() => expect(names()).toEqual(["Satu Vuorela", "Aksel Rannik"]));
    expect(screen.getByRole("button", { name: "Save to see your changes" })).toBeTruthy();
    press("Discard");
    expect(names()).toEqual(["Aksel Rannik", "Satu Vuorela"]);
  });
});

it("a project sheet says what the profile says, without the points they leave out", () => {
  const pickable = (key: string, name: string, points: string[]) => ({
    key, name, kind: "project" as const, about: "", when: "2024", points, tools: ["React"],
  });
  const chosen = { key: "a", name: "Bus map", about: "", left_out: [], tools: ["React"] };
  const gone = { ...chosen, key: "z", name: "Long gone" };
  data.sheet = page({
    kind: "projects", label: "Selected projects", title: "Selected projects",
    content: { kind: "projects", chosen: [chosen, gone] },
    to_pick: [pickable("a", "Bus map", ["Shows buses.", "Reads an API."]), pickable("b", "Feed", [])],
  });
  render(<SheetView id="s" applicationId="a1" />);
  expect(screen.getByText("It isn't on your profile any more, so it's not on the sheet.")).toBeTruthy();
  fireEvent.click(screen.getByRole("checkbox", { name: "Reads an API." }));
  press("Add Feed");
  type("Title", "Two projects");
  press("Save changes");
  expect(sent()).toEqual({
    title: "Two projects",
    content: {
      kind: "projects",
      chosen: [{ ...chosen, left_out: ["Reads an API."] }, gone, { ...chosen, key: "b", name: "Feed" }],
    },
  });
  expect(screen.queryByRole("button", { name: "Add Feed" })).toBeNull();
  expect(screen.getByRole("link", { name: "Back to the application" }).getAttribute("href")).toBe("/applications/a1#pack");
});

it("a text shows what the ad says about it, and when it's too long", () => {
  const line = "Send a research plan of two pages at most.";
  const asked: Pack["asked"] = [
    { what: "statement", named: "Research plan", line, optional: false, most_pages: 2, is_there: true },
  ];
  data.pack = aPack({ asked });
  data.pages = { pages: ["a", "b", "c"], left_out: [] };
  data.sheet = page({
    kind: "statement", label: "Research plan", title: "Research plan",
    made_for: { application: "a1", job: "Researcher", company: "Saunavuoro" },
    content: { kind: "statement", parts: [{ heading: "Background", text: "Buses are late." }] },
  });
  render(<SheetView id="s" />);
  expect(screen.getByText(`“${line}”`, { exact: false })).toBeTruthy();
  expect(screen.getByText("The ad wants two pages at most, and this takes three pages.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Researcher at Saunavuoro" })).toBeTruthy();
  type("Title", "");
  press("Save changes");
  expect(screen.getByText("Say what it is, such as a research plan.")).toBeTruthy();
  expect(hooks.save.mutate).not.toHaveBeenCalled();
});

describe("a new document", () => {
  const show = (props: { application?: string; text?: string } = {}) =>
    render(<NewSheetDialog open onOpenChange={() => undefined} {...props} />);

  it("for one job is a text with its usual headings", () => {
    show({ application: "a1" });
    expect(screen.getByText(/It's there for your other applications, too\./)).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: "A text of your own" }));
    press("Make it");
    expect(screen.getByText("Say what it is.")).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: "Research plan" }));
    press("Make it");
    expect(hooks.make.mutate.mock.lastCall?.[0]).toEqual({
      kind: "statement", application: "a1", along: "a1", title: "Research plan",
      content: { kind: "statement", parts: [{ heading: "Background", text: "" }] },
    });
    act(() => hooks.make.mutate.mock.lastCall![1]!.onSuccess!({ id: "n" }));
    expect(router.push).toHaveBeenCalledWith("/documents/sheets/n?for=a1");
  });

  it("can be an answer that they have already", () => {
    show({ application: "a1", text: "I like buses." });
    expect(screen.queryByRole("radio", { name: "List of references" })).toBeNull();
    type("Title", "Why buses");
    press("Make it");
    expect(hooks.make.mutate.mock.lastCall?.[0]).toMatchObject({
      title: "Why buses", content: { kind: "statement", parts: [{ heading: null, text: "I like buses." }] },
    });
  });
});

it("the list leads to each of them, and deletes one", async () => {
  render(<SheetsSection />);
  expect(screen.getByRole("link", { name: "References" }).getAttribute("href")).toBe("/documents/sheets/s");
  await pick("More for References", "Delete");
  press("Delete");
  expect(hooks.remove.mutate.mock.lastCall?.[0]).toBe("s");
});
