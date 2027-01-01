import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { LetterFrame, WrittenText } from "@/lib/api/client";

import { AroundLetter } from "./around-letter";

const save = vi.hoisted(() => ({
  mutate: vi.fn<(body: unknown, options?: { onSuccess?: () => void }) => void>(),
  reset: vi.fn(),
  isPending: false,
  error: null,
}));
vi.mock("@/lib/api/texts", () => ({ useAroundLetter: () => save }));

const FRAME: LetterFrame = {
  subject: "", address: [], own: "", lists_files: false,
  usual_subject: "Application for Backend Developer", usual_address: ["Neea Turunen", "Kaarnavene Labs"],
};

function show(frame: Partial<LetterFrame> | null = {}) {
  const around = frame && { ...FRAME, ...frame };
  render(<AroundLetter applicationId="b" letter={{ id: "a", around } as WrittenText} />);
}
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const field = (name: RegExp) => screen.getByLabelText<HTMLInputElement>(name);
const type = (name: RegExp, value: string) => fireEvent.change(field(name), { target: { value } });

beforeEach(() => save.mutate.mockClear());
afterEach(cleanup);

describe("AroundLetter", () => {
  it("says what's on the page, and offers more", () => {
    show();
    expect(screen.getByText(
      "On the page it's headed “Application for Backend Developer” and addressed to Neea Turunen, Kaarnavene Labs.",
    )).toBeTruthy();
    press("Add to the page");
    expect(field(/^Subject line/).placeholder).toBe("Application for Backend Developer");
    expect(field(/^Who it's addressed to/).placeholder).toBe("Neea Turunen\nKaarnavene Labs");
  });

  it("keeps what they type, a line of the address each", () => {
    show();
    press("Add to the page");
    type(/^Subject line/, "Backend developer for your port team");
    type(/^Who it's addressed to/, "Neea Turunen\n\nSatamakatu 4\n33200 Tampere");
    type(/^A paragraph of your own/, "I could start on 1 March.");
    fireEvent.click(field(/^List what goes along/));
    press("Save");
    expect(save.mutate.mock.lastCall![0]).toEqual({
      subject: "Backend developer for your port team",
      address: ["Neea Turunen", "Satamakatu 4", "33200 Tampere"],
      own: "I could start on 1 March.",
      lists_files: true,
    });
  });

  it("closes once it's saved", () => {
    save.mutate.mockImplementationOnce((_, options) => options?.onSuccess?.());
    show({ own: "I could start on 1 March.", lists_files: true });
    expect(screen.getByText("I could start on 1 March.")).toBeTruthy();
    expect(screen.getByText(/Your own paragraph comes before the goodbye\. At the foot it names what goes along\.$/)).toBeTruthy();
    press("Change it");
    press("Save");
    expect(screen.getByRole("button", { name: "Change it" })).toBeTruthy();
  });

  it("has room for five lines of an address", () => {
    show({ address: ["One", "Two", "Three", "Four", "Five"] });
    press("Change it");
    type(/^Who it's addressed to/, "One\nTwo\nThree\nFour\nFive\nSix");
    expect(screen.getByText("There's room for 5 lines.")).toBeTruthy();
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Save" }).disabled).toBe(true);
  });

  it("has nothing to say about other texts", () => {
    show(null);
    expect(document.body.textContent).toBe("");
  });
});
