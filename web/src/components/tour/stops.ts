export type Stop = {
  key: string;
  /** The page it's on. */
  path: string;
  /** What to point at: the first of these that's on the page and in sight. */
  targets: string[];
  title: string;
  body: string;
};

/** Where the tour goes. Without a CV there are no scores and no picks to show yet, so it says what they'll be. */
export function stopsFor(ready: boolean): Stop[] {
  return [
    {
      key: "picks",
      path: "/today",
      targets: ["[aria-labelledby=daily-picks] [data-job]", "[data-tour=next-picks]", "[aria-labelledby=setup-title]"],
      title: "Your mornings start here",
      body: ready
        ? "Each morning you find up to five new jobs that fit you, and why. They come by email too, if you like."
        : "Once your CV is in, you find up to five new jobs that fit you here each morning, and why. They come by email too, if you like.",
    },
    {
      key: "score",
      path: "/jobs",
      targets: ["[data-job] [data-tour=score]", "[data-job]"],
      title: "Every job gets a score",
      body: ready
        ? "From 0 to 100, for how well it fits you. Open a job, and you see line by line what you have, what's missing and where your CV says so."
        : "Once your CV is in, you see from 0 to 100 how well each one fits you. Open a job for the reasons, line by line: what you have and what's missing.",
    },
    {
      key: "add",
      path: "/jobs",
      targets: ["a[href^='/jobs/add']"],
      title: "Found one somewhere else?",
      body: "Bring it along with a link, the text, a file or a photo of the ad. Then it's treated like all the others.",
    },
    {
      key: "board",
      path: "/applications",
      targets: ["section"],
      title: "What you save goes on a board",
      body: "Each job there has a page for its own CV, letter, emails and interviews. Landswell drafts them, and you send them.",
    },
    {
      key: "agent",
      path: "/agent",
      targets: ["form", "[aria-labelledby=ideas]"],
      title: "Hand over a goal",
      body: "The agent searches, reads ads, looks employers up and drafts letters. You see every step, and it asks before it changes anything.",
    },
    {
      key: "search",
      path: "/agent",
      targets: ["[data-tour=search]"],
      title: "From here you get anywhere",
      body: "To any page, a job or an action. This tour is in there too, should you want it again.",
    },
  ];
}
