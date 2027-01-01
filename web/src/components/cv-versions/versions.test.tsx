import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CvForJob, CvVersion, CvVersionPage, CvVersions } from "@/lib/api/client";

import { KeepAsVersion } from "./keep-as-version";
import { NewVersion } from "./new-version";
import { StartsFrom } from "./starts-from";
import { VersionRow } from "./version-row";
import { VersionView } from "./version-view";

type Options = { onSuccess?: (page: unknown) => void };
const { action, hooks, router, data } = vi.hoisted(() => {
  const action = () => ({
    mutate: vi.fn<(said?: unknown, options?: Options) => void>(), reset: vi.fn(), isPending: false, isSuccess: false,
    error: null as unknown, variables: undefined,
  });
  return {
    action,
    hooks: {
      add: action(), rename: action(), like: action(), sort: action(), remove: action(), download: action(), begin: action(),
    },
    router: { push: vi.fn(), replace: vi.fn() },
    data: { known: {} as unknown, version: {} as unknown },
  };
});
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/documents" }));
vi.mock("@/lib/api/cv-versions", () => ({
  useCvVersions: () => ({ data: data.known, error: null }),
  useCvVersion: () => ({ data: data.version, error: null }),
  useCvVersionLength: () => ({ data: { pages: 2, at_most: 1 } }),
  useAddCvVersion: () => hooks.add,
  useRenameCvVersion: () => hooks.rename,
  useMakeVersionLike: () => hooks.like,
  useSortCvVersion: () => hooks.sort,
  useDeleteCvVersion: () => hooks.remove,
  useDownloadCvVersion: () => hooks.download,
}));
vi.mock("@/lib/api/cvs", () => ({ useBeginFrom: () => hooks.begin }));
vi.mock("@/lib/api/queries", () => ({ useMe: () => ({ data: { profile: { full_name: "Mira Lind" } } }) }));
vi.mock("@/components/cv/cv-sheet", () => ({ CvSheet: ({ of }: { of: unknown }) => <p>{JSON.stringify(of)}</p> }));
vi.mock("@/components/documents/reading", () => ({ ReadingButton: () => null }));

const DATA = { id: "v", name: "Data jobs", roles: ["data_engineering"], changed: 1, used_by: 2 } as CvVersion;
const page = (more: Partial<CvVersionPage> = {}) => ({ ...DATA, changes: [], ...more }) as CvVersionPage;
const work = ["Data engineering", "Analytics", "Backend", "Software", "Frontend", "Full stack", "Mobile", "Cloud", "Security"]
  .map((label) => ({ value: label.toLowerCase().replaceAll(" ", "_"), label }));
const known = (items: CvVersion[] = [], at_most = 8): CvVersions => ({ items, work, at_most });
const start = (more: Partial<CvForJob["start"]> = {}) => ({
  version: null, fitting: null, versions: [], roles: ["data_engineering"], ...more,
});
const cv = (more: Partial<CvForJob> = {}) =>
  ({ status: "ready", accepted: 2, updated_at: "2027-01-01T10:00:00Z", start: start(), ...more }) as CvForJob;
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  for (const key of Object.keys(hooks) as (keyof typeof hooks)[]) hooks[key] = action();
  Object.assign(data, { known: known([DATA]), version: page() });
  vi.clearAllMocks();
});
afterEach(cleanup);

describe("where a CV starts", () => {
  const both = [{ id: "v", name: "Data jobs" }, { id: "b", name: "Backend" }];

  it("isn't asked while there are no versions", () => {
    render(<StartsFrom applicationId="a" cv={cv()} />);
    expect(screen.queryByText("Starts from")).toBeNull();
  });

  it("can be another version, or the profile", () => {
    render(<StartsFrom applicationId="a" cv={cv({ start: start({ version: "v", fitting: "v", versions: both }) })} />);
    expect((screen.getByRole("radio", { name: "Data jobs" }) as HTMLInputElement).checked).toBe(true);
    expect(screen.getByText(/^That's your version for this kind of job\./)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open Data jobs" }).getAttribute("href")).toBe("/documents/versions/v");
    fireEvent.click(screen.getByRole("radio", { name: "Backend" }));
    expect(hooks.begin.mutate).toHaveBeenLastCalledWith("b");
    fireEvent.click(screen.getByRole("radio", { name: "Your profile" }));
    expect(hooks.begin.mutate).toHaveBeenLastCalledWith(null);
  });

  it("says which version fits when another one was picked", () => {
    const { rerender } = render(<StartsFrom applicationId="a" cv={cv({ start: start({ fitting: "v", versions: both }) })} />);
    expect(screen.getByText("Data jobs is your version for this kind of job.")).toBeTruthy();
    rerender(<StartsFrom applicationId="a" cv={cv({ start: start({ versions: both }) })} />);
    expect(screen.getByText("None of your versions is for this kind of job.")).toBeTruthy();
  });
});

describe("keeping a CV as a version", () => {
  it("waits until something on it is theirs", () => {
    render(<KeepAsVersion applicationId="a" cv={cv({ accepted: 0 })} />);
    expect(screen.queryByRole("region")).toBeNull();
  });

  it("asks for a name and the jobs, and then leads to it", () => {
    data.known = known();
    render(<KeepAsVersion applicationId="a" cv={cv()} />);
    press("Keep as a version");
    const dialog = within(screen.getByRole("dialog", { name: "Keep this CV as a version" }));
    expect((dialog.getByLabelText("Name") as HTMLInputElement).value).toBe("Data engineering jobs");
    fireEvent.click(dialog.getByRole("checkbox", { name: "Analytics" }));
    fireEvent.click(dialog.getByRole("button", { name: "Keep it" }));
    const [body, options] = hooks.add.mutate.mock.lastCall!;
    expect(body).toEqual({
      name: "Data engineering jobs", roles: ["data_engineering", "analytics"], application: "a",
    });
    act(() => options?.onSuccess?.(page({ name: "Data engineering jobs" })));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("link", { name: "Data engineering jobs" }).getAttribute("href")).toBe("/documents/versions/v");
  });

  it("updates the version it started from, and says so until something changes", () => {
    const from = start({ version: "v", fitting: "v", versions: [{ id: "v", name: "Data jobs" }] });
    const { rerender } = render(<KeepAsVersion applicationId="a" cv={cv({ start: from })} />);
    press("Update Data jobs");
    const [id, options] = hooks.like.mutate.mock.lastCall!;
    expect(id).toBe("v");
    act(() => options?.onSuccess?.(page()));
    // What was changed here is in the version now.
    rerender(<KeepAsVersion applicationId="a" cv={cv({ start: from, accepted: 0, updated_at: "2027-01-01T10:01:00Z" })} />);
    expect(screen.getByRole("status").textContent).toBe("It says the same now: Data jobs");
    expect((screen.getByRole("button", { name: "Update Data jobs" }) as HTMLButtonElement).disabled).toBe(true);
    rerender(<KeepAsVersion applicationId="a" cv={cv({ start: from, accepted: 1, updated_at: "2027-01-01T10:02:00Z" })} />);
    expect(screen.getByRole("status").textContent).toBe("");
  });

  it("says when there's no more room", () => {
    data.known = known([DATA, { ...DATA, id: "b" }], 2);
    render(<KeepAsVersion applicationId="a" cv={cv()} />);
    expect(screen.queryByRole("button", { name: "Keep as a version" })).toBeNull();
    expect(screen.getByText("There's room for 2 versions, and you have that many.")).toBeTruthy();
  });
});

describe("a new version", () => {
  it("needs a name, and opens when it's there", () => {
    render(<NewVersion known={known()} />);
    press("New version");
    const dialog = within(screen.getByRole("dialog"));
    fireEvent.click(dialog.getByRole("button", { name: "Make it" }));
    expect(dialog.getByText("Give it a name")).toBeTruthy();
    expect(hooks.add.mutate).not.toHaveBeenCalled();
    // The rest of the kinds of work come when someone asks.
    expect(dialog.queryByRole("checkbox", { name: "Security" })).toBeNull();
    fireEvent.click(dialog.getByRole("button", { name: "More kinds of work" }));
    fireEvent.click(dialog.getByRole("checkbox", { name: "Security" }));
    fireEvent.change(dialog.getByLabelText("Name"), { target: { value: " Banks " } });
    fireEvent.click(dialog.getByRole("button", { name: "Make it" }));
    const [body, options] = hooks.add.mutate.mock.lastCall!;
    expect(body).toEqual({ name: "Banks", roles: ["security"], application: null });
    act(() => options?.onSuccess?.(page({ id: "new" })));
    expect(router.push).toHaveBeenCalledWith("/documents/versions/new");
  });
});

describe("a version in the list", () => {
  it("says what it's for and who uses it, and comes as a file", async () => {
    render(<VersionRow version={DATA} known={known([DATA])} />);
    expect(screen.getByText("For data engineering, and 2 applications start from it")).toBeTruthy();
    fireEvent.keyDown(screen.getByRole("button", { name: "More for Data jobs" }), { key: "Enter" });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Download PDF" }));
    expect(hooks.download.mutate).toHaveBeenCalledWith("pdf");
  });

  it("is asked about before it goes", async () => {
    render(<VersionRow version={DATA} known={known([DATA])} />);
    fireEvent.keyDown(screen.getByRole("button", { name: "More for Data jobs" }), { key: "Enter" });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Delete" }));
    const asked = within(await screen.findByRole("dialog", { name: "Delete Data jobs?" }));
    expect(asked.getByText(/^2 applications start from it\. A CV that you sent or changed/)).toBeTruthy();
    fireEvent.click(asked.getByRole("button", { name: "Delete" }));
    expect(hooks.remove.mutate.mock.lastCall?.[0]).toBe("v");
  });
});

describe("the page of a version", () => {
  it("shows the CV to change, and how long it gets", () => {
    render(<VersionView id="v" />);
    expect(screen.getByRole("heading", { level: 1, name: "Data jobs" })).toBeTruthy();
    expect(screen.getByText("A version of your CV for data engineering, and 2 applications start from it")).toBeTruthy();
    expect(screen.getByText('{"version":"v"}')).toBeTruthy();
    expect(screen.getByText(/^You want one page at most, and it doesn't fit\./)).toBeTruthy();
    press("Put first what these jobs ask for");
    expect(hooks.sort.mutate).toHaveBeenCalled();
  });

  it("doesn't offer to sort what's sorted, or what's for no kind of job", () => {
    data.version = page({ changes: [{ kind: "skills" }] as CvVersionPage["changes"] });
    const { rerender } = render(<VersionView id="v" />);
    expect(screen.queryByRole("button", { name: /^Put first/ })).toBeNull();
    data.version = page({ roles: [] });
    rerender(<VersionView id="v" />);
    expect(screen.queryByRole("button", { name: /^Put first/ })).toBeNull();
    expect(screen.getByText(/^A version of your CV for the jobs you pick it for/)).toBeTruthy();
  });

  it("takes another name, and goes back to the documents once it's deleted", () => {
    render(<VersionView id="v" />);
    press("Name and jobs");
    const dialog = within(screen.getByRole("dialog", { name: "Name and jobs" }));
    fireEvent.change(dialog.getByLabelText("Name"), { target: { value: "Banks" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    const [body, options] = hooks.rename.mutate.mock.lastCall!;
    expect(body).toEqual({ name: "Banks", roles: ["data_engineering"] });
    act(() => options?.onSuccess?.(page()));
    press("Delete");
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
    act(() => hooks.remove.mutate.mock.lastCall?.[1]?.onSuccess?.(undefined));
    expect(router.replace).toHaveBeenCalledWith("/documents");
  });
});
