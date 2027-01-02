import { InfiniteQueryObserver, QueryClient, QueryObserver } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { askAnewAfterChanges } from "./fresh";

/** An API that answers when it's told to. */
function slowApi<Answer>() {
  const waiting: ((answer: Answer) => void)[] = [];
  const ask = vi.fn(() => new Promise<Answer>((answer) => waiting.push(answer)));
  return { ask, answers: (at: number, answer: Answer) => waiting[at](answer) };
}

describe("askAnewAfterChanges", () => {
  let client: QueryClient;
  beforeEach(() => {
    client = new QueryClient();
    askAnewAfterChanges(client.getQueryCache());
  });

  it("keeps what was saved while an older answer was on its way", async () => {
    const api = slowApi<string>();
    client.setQueryData(["answer"], "nothing yet");
    const observer = new QueryObserver(client, { queryKey: ["answer"], queryFn: api.ask });
    const stop = observer.subscribe(() => {});
    expect(api.ask).toHaveBeenCalledTimes(1);

    client.setQueryData(["answer"], "Around 4,200.");
    await vi.waitFor(() => expect(api.ask).toHaveBeenCalledTimes(2));
    api.answers(0, "nothing yet");
    await Promise.resolve();
    expect(client.getQueryData(["answer"])).toBe("Around 4,200.");

    api.answers(1, "Around 4,200, checked.");
    await vi.waitFor(() => expect(client.getQueryData(["answer"])).toBe("Around 4,200, checked."));
    expect(client.isFetching()).toBe(0);
    stop();
  });

  it("asks nothing when nothing is on its way", async () => {
    const api = slowApi<string>();
    const observer = new QueryObserver(client, { queryKey: ["answer"], queryFn: api.ask, initialData: "", staleTime: Infinity });
    const stop = observer.subscribe(() => {});
    client.setQueryData(["answer"], "Around 4,200.");
    await new Promise((later) => setTimeout(later, 10));
    expect(api.ask).not.toHaveBeenCalled();
    stop();
  });

  it("still loads the next page of a list", async () => {
    const api = slowApi<string[]>();
    const pages = vi.fn<(page: number) => Promise<string[]>>(api.ask);
    const observer = new InfiniteQueryObserver(client, {
      queryKey: ["jobs"],
      queryFn: ({ pageParam }) => pages(pageParam),
      initialPageParam: 0,
      getNextPageParam: (_, all) => all.length,
      initialData: { pages: [["Backend"]], pageParams: [0] },
      staleTime: Infinity,
    });
    const stop = observer.subscribe(() => {});
    void observer.fetchNextPage();
    await vi.waitFor(() => expect(pages).toHaveBeenLastCalledWith(1));
    client.setQueryData(["jobs"], { pages: [["Backend, saved"]], pageParams: [0] });
    await vi.waitFor(() => expect(pages).toHaveBeenCalledTimes(2));
    expect(pages).toHaveBeenLastCalledWith(1);
    api.answers(1, ["Data"]);
    await vi.waitFor(() =>
      expect(client.getQueryData(["jobs"])).toEqual({ pages: [["Backend, saved"], ["Data"]], pageParams: [0, 1] }),
    );
    stop();
  });
});
