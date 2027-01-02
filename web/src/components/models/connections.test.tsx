import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";
import { originsHere } from "@/lib/local-models";
import { choicesWith, OPENAI } from "@/lib/models.fixture";

import { AddAccount, Connections } from "./connections";

const { connect, pick, changeKey, remove, there, find } = vi.hoisted(() => ({
  connect: { mutateAsync: vi.fn(), reset: vi.fn(), error: null as Error | null },
  find: vi.fn(),
  pick: { mutate: vi.fn(), isPending: false, error: null as Error | null, variables: undefined as unknown },
  changeKey: { mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null as Error | null },
  remove: { mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null as Error | null },
  there: { data: { models: [{ name: "gpt-5.6", title: "GPT-5.6", strength: 62 }], strongest: "gpt-5.6" }, isPending: false },
}));
const PROVIDERS = [
  { id: "openai", name: "OpenAI", home: "United States", keys_at: "https://platform.openai.com/api-keys", needs: null },
  { id: "mistral", name: "Mistral", home: "France", keys_at: "https://console.mistral.ai/api-keys", needs: null },
  { id: "azure", name: "Microsoft Foundry", home: "United States", keys_at: "https://ai.azure.com", needs: "resource" },
  {
    id: "ollama-here", name: "Ollama", home: "This computer", keys_at: "https://docs.ollama.com/faq", needs: "address",
    here: true, address: "http://localhost:11434/v1",
  },
];
const OLLAMA = { ...OPENAI, id: "0a1b2c3d-0000-4000-8000-000000000002", provider: "ollama-here", name: "Ollama", address: "http://localhost:11434/v1" };
vi.mock("@/lib/local-models", async (original) => ({ ...(await original<object>()), findProgram: find }));
vi.mock("@/lib/api/models", () => ({
  usePlaces: () => ({ data: { providers: PROVIDERS }, error: null }),
  useConnectPlace: () => connect,
  useConnectedModels: () => there,
  usePickModel: () => pick,
  useChangeKey: () => changeKey,
  useDisconnectPlace: () => remove,
}));

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  Element.prototype.scrollIntoView = vi.fn();
  connect.mutateAsync.mockResolvedValue(choicesWith({}, null, [OPENAI]));
  Object.assign(changeKey, { error: null });
});
afterEach(() => {
  cleanup();
  window.localStorage.clear();
});

function add() {
  render(<AddAccount choices={choicesWith({ cv: { name: "a", title: "A", own: true, at: null } }, {})} />);
  fireEvent.click(screen.getByRole("button", { name: "Add your own" }));
  return within(screen.getByRole("dialog"));
}
const type = (field: HTMLElement, value: string) => fireEvent.change(field, { target: { value } });

describe("Adding an account", () => {
  it("goes from the company to its key, and on to a model", async () => {
    const dialog = add();
    type(dialog.getByPlaceholderText("Find a company or a program"), "fran");
    // What to do with any other address never leaves the list.
    expect(dialog.getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Mistral France",
      "Any other address A company that isn't here, or a server of your own",
    ]);
    type(dialog.getByPlaceholderText("Find a company or a program"), "");
    fireEvent.click(dialog.getByRole("option", { name: /^OpenAI/ }));
    expect(dialog.getByRole("link", { name: "Make a key there (opens in a new tab)" }).getAttribute("href")).toBe(
      "https://platform.openai.com/api-keys",
    );
    expect(dialog.queryByLabelText(/^Address/)).toBeNull();
    const key = dialog.getByLabelText("Key");
    expect(key.getAttribute("type")).toBe("password");
    type(key, " sk-made-up ");
    fireEvent.click(dialog.getByRole("button", { name: "Connect" }));

    await waitFor(() => expect(dialog.getByRole("heading", { name: "OpenAI is connected" })).toBeTruthy());
    expect(connect.mutateAsync.mock.lastCall?.[0]).toMatchObject({ provider: "openai", key: "sk-made-up" });
    // The CV already has a model of their own, so that stays as it is.
    fireEvent.click(dialog.getByRole("checkbox", { name: "Interview practice" }));
    fireEvent.click(dialog.getByRole("option", { name: /^GPT-5.6/ }));
    const [wanted, { onSuccess }] = pick.mutate.mock.lastCall!;
    expect(wanted).toEqual({ kinds: ["writing", "agent"], name: "gpt-5.6", own: true, at: OPENAI.id });
    onSuccess();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("shows what's wrong with it beside the field", async () => {
    connect.mutateAsync.mockRejectedValue(
      new ApiError(422, "key_refused", "OpenAI doesn't accept this key.", { key: "OpenAI doesn't accept this key." }),
    );
    const dialog = add();
    fireEvent.click(dialog.getByRole("option", { name: /^OpenAI/ }));
    fireEvent.click(dialog.getByRole("button", { name: "Connect" }));
    expect(await dialog.findByText("Paste a key.")).toBeTruthy();
    expect(connect.mutateAsync).not.toHaveBeenCalled();
    type(dialog.getByLabelText("Key"), "sk-wrong");
    fireEvent.click(dialog.getByRole("button", { name: "Connect" }));
    expect(await dialog.findByText("OpenAI doesn't accept this key.")).toBeTruthy();
    expect(dialog.getByLabelText("Key").getAttribute("aria-invalid")).toBe("true");
  });

  it("asks for a resource where one has its own", () => {
    const dialog = add();
    fireEvent.click(dialog.getByRole("option", { name: /^Microsoft Foundry/ }));
    expect(dialog.getByLabelText("The address of your resource")).toBeTruthy();
    fireEvent.click(dialog.getByRole("button", { name: "Back" }));
    expect(dialog.getByPlaceholderText("Find a company or a program")).toBeTruthy();
  });

  it("takes a server of their own, in any of the three formats", async () => {
    const dialog = add();
    fireEvent.click(dialog.getByRole("option", { name: /^Any other address/ }));
    type(dialog.getByLabelText("Address"), "https://models.example.com");
    type(dialog.getByLabelText("Format"), "messages");
    fireEvent.click(dialog.getByRole("button", { name: "Connect" }));
    await waitFor(() => expect(connect.mutateAsync).toHaveBeenCalled());
    expect(connect.mutateAsync.mock.lastCall?.[0]).toEqual({
      provider: "custom", key: "", place: "https://models.example.com", name: "", speaks: "messages", header: "",
    });
  });
});

describe("The accounts they have", () => {
  const picked = { name: "gpt-5.6", title: "GPT-5.6", own: true, at: OPENAI.id };

  it("says what goes through each of them, and what's wrong", () => {
    const said = "GPT-5.6 didn't answer: your account at OpenAI has no credit or no free use left.";
    const another = { ...OPENAI, id: "2", provider: "custom", name: "My server", address: "https://models.example.com/v1" };
    render(
      <Connections
        choices={choicesWith({ writing: picked, agent: picked }, null, [{ ...OPENAI, trouble: "no_credit", said }, another])}
      />,
    );
    const [openai, server] = screen.getAllByRole("listitem");
    expect(openai!.textContent).toContain("It does the work for letters and the agent.");
    expect(within(openai!).getByRole("status").textContent).toBe(said);
    expect(server!.textContent).toContain("models.example.com");
    expect(server!.textContent).toContain("Nothing goes through it yet.");
  });

  it("takes a new key", () => {
    render(<Connections choices={choicesWith({}, null, [OPENAI])} />);
    fireEvent.click(screen.getByRole("button", { name: "New key for OpenAI" }));
    type(screen.getByLabelText("Key"), "sk-another");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(changeKey.mutate.mock.lastCall?.[0]).toEqual({ id: OPENAI.id, key: "sk-another" });
  });

  it("forgets one, after asking", () => {
    render(<Connections choices={choicesWith({ cv: picked }, null, [OPENAI])} />);
    fireEvent.click(screen.getByRole("button", { name: "Remove OpenAI" }));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText(/^Landswell forgets the key, and free models do its work again\./)).toBeTruthy();
    fireEvent.click(dialog.getByRole("button", { name: "Remove" }));
    expect(remove.mutate.mock.lastCall?.[0]).toBe(OPENAI.id);
  });
});

describe("A program on this computer", () => {
  it("says what's in the way, and connects once it's out of it", async () => {
    connect.mutateAsync.mockResolvedValue(choicesWith({}, null, [OLLAMA]));
    find.mockResolvedValueOnce({ inTheWay: "shut" });
    const dialog = add();
    expect(dialog.getByRole("group", { name: "On this computer" })).toBeTruthy();
    fireEvent.click(dialog.getByRole("option", { name: /^Ollama/ }));
    expect((dialog.getByLabelText("Address") as HTMLInputElement).value).toBe("http://localhost:11434");
    fireEvent.click(dialog.getByRole("button", { name: "Connect" }));

    const alert = within(await dialog.findByRole("alert"));
    expect(alert.getByText("Ollama is running, but it doesn't let this page in yet.")).toBeTruthy();
    fireEvent.click(alert.getByRole("radio", { name: "Windows" }));
    expect(alert.getByText(`setx OLLAMA_ORIGINS "${window.location.origin}"`)).toBeTruthy();
    fireEvent.click(alert.getByRole("radio", { name: "Mac" }));
    expect(alert.getByText(`launchctl setenv OLLAMA_ORIGINS "${window.location.origin}"`)).toBeTruthy();
    expect(connect.mutateAsync).not.toHaveBeenCalled();
    expect(originsHere()).toEqual([]);

    find.mockResolvedValueOnce({ address: "http://localhost:11434/v1" });
    fireEvent.click(dialog.getByRole("button", { name: "Connect" }));
    await dialog.findByRole("heading", { name: "Ollama is connected" });
    expect(connect.mutateAsync.mock.lastCall?.[0]).toMatchObject({
      provider: "ollama-here", place: "http://localhost:11434/v1", key: "",
    });
    expect(originsHere()).toEqual(["http://localhost:11434"]);
  });

  it("forgets it again when our server couldn't use it", async () => {
    connect.mutateAsync.mockRejectedValue(new ApiError(422, "cannot_reach", "Ollama didn't answer."));
    find.mockResolvedValue({ address: "http://localhost:11434/v1" });
    const dialog = add();
    fireEvent.click(dialog.getByRole("option", { name: /^Ollama/ }));
    fireEvent.click(dialog.getByRole("button", { name: "Connect" }));
    await waitFor(() => expect(connect.mutateAsync).toHaveBeenCalled());
    await waitFor(() => expect(dialog.getByRole("button", { name: "Connect" })).toBeTruthy());
    expect(originsHere()).toEqual([]);
  });

  it("can be used from another browser on the same computer", async () => {
    render(<Connections choices={choicesWith({}, null, [OLLAMA])} />);
    expect(screen.getByText(/^You connected it in another browser/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^New key/ })).toBeNull();
    find.mockResolvedValue({ inTheWay: "not_running" });
    fireEvent.click(screen.getByRole("button", { name: "Look for it here" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Is Ollama running on this computer?");
    find.mockResolvedValue({ address: "http://localhost:11434/v1" });
    fireEvent.click(screen.getByRole("button", { name: "Look for it here" }));
    await waitFor(() => expect(screen.queryByText(/^You connected it in another browser/)).toBeNull());
    expect(originsHere()).toEqual(["http://localhost:11434"]);

    fireEvent.click(screen.getByRole("button", { name: "Remove Ollama" }));
    expect(screen.getByRole("dialog").textContent).toContain("The program on your computer stays as it is.");
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Remove" }));
    act(() => remove.mutate.mock.lastCall![1].onSuccess(choicesWith()));
    expect(originsHere()).toEqual([]);
  });
});
