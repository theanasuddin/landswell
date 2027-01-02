import { describe, expect, it } from "vitest";

import { mayDo, wishIn } from "./assistants";

describe("What an app asks for", () => {
  it("is in the address of our page", () => {
    const params = new URLSearchParams({
      client_id: "https://example.com/app.json",
      redirect_uri: "https://example.com/back",
      response_type: "code",
      code_challenge: "abc",
      code_challenge_method: "S256",
      state: "",
      something_else: "1",
    });
    expect(wishIn(params)).toEqual({
      client_id: "https://example.com/app.json",
      redirect_uri: "https://example.com/back",
      response_type: "code",
      code_challenge: "abc",
      code_challenge_method: "S256",
      // It wants back what it sent, an empty one too.
      state: "",
    });
  });

  it("isn't there for someone who came by themselves", () => {
    expect(wishIn(new URLSearchParams())).toBeNull();
    expect(wishIn(new URLSearchParams({ client_id: "x" }))).toBeNull();
  });

  it("says what one may do", () => {
    expect(mayDo({ may_change: false })).toBe("Can only look");
    expect(mayDo({ may_change: true })).toMatch(/your board$/);
  });
});
