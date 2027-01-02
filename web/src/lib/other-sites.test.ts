import { describe, expect, it } from "vitest";

import { firstTown, OTHER_SITES } from "./other-sites";

const opens = (name: string, words: string, town: string) =>
  OTHER_SITES.find((site) => site.name === name)!.href(words, town);

describe("the search on other sites", () => {
  it("has the words and the town filled in where a site takes them", () => {
    expect(opens("LinkedIn", "data engineer", "Tampere")).toBe(
      "https://www.linkedin.com/jobs/search/?keywords=data+engineer&location=Tampere",
    );
    expect(opens("Duunitori", "data engineer", "Tampere")).toBe(
      "https://duunitori.fi/tyopaikat?haku=data+engineer&alue=tampere",
    );
    expect(opens("The Hub", "data engineer", "Tampere")).toBe(
      "https://thehub.io/jobs?countryCode=FI&search=data+engineer",
    );
    expect(opens("Careerjet", "Data engineer (Python)", "Jyväskylä")).toBe(
      "https://www.careerjet.fi/tyopaikat-data-engineer-python/Jyvaskyla",
    );
    expect(opens("Jobs in Helsinki", "R&D engineer", "")).toBe("https://jobsinhelsinki.com/vacancies/r-d-engineer");
  });

  it("opens the whole list when there are no words", () => {
    expect(opens("LinkedIn", "", "")).toBe("https://www.linkedin.com/jobs/search/?location=Finland");
    expect(opens("Duunitori", "", "")).toBe("https://duunitori.fi/tyopaikat");
    expect(opens("Careerjet", "", "Tampere")).toBe("https://www.careerjet.fi/");
    expect(opens("Jobs in Helsinki", "", "")).toBe("https://jobsinhelsinki.com/vacancies");
  });

  it("always makes an address that can be opened", () => {
    for (const site of OTHER_SITES) {
      for (const words of ["", "C++ / C#", "päällikkö", "a?b=c&d#e", "../.."]) {
        const address = new URL(site.href(words, "Äänekoski"));
        expect(address.protocol).toBe("https:");
        expect(address.hash).toBe("");
      }
    }
  });

  it("takes the first town among the places", () => {
    expect(firstTown(["Remote", "Finland", "Tampere, Finland", "Helsinki"])).toBe("Tampere");
    expect(firstTown(["Europe"])).toBe("");
    expect(firstTown([])).toBe("");
  });
});
