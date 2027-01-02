import { describe, expect, it } from "vitest";

import { lightOn, placeCard, scrollFor, type Box } from "./place";

const DESKTOP = { width: 1440, height: 900 };
const PHONE = { width: 390, height: 844 };
const CARD = { width: 368, height: 210 };

const box = (top: number, left: number, width: number, height: number): Box => ({ top, left, width, height });

describe("where the page scrolls to", () => {
  it("stays when everything is in sight", () => {
    expect(scrollFor(box(200, 400, 800, 200), CARD, DESKTOP)).toBe(0);
  });

  it("brings it to the middle of the room that the card leaves", () => {
    // On a phone that's from 68 to 610.
    const down = scrollFor(box(700, 20, 350, 100), CARD, PHONE);
    expect(700 - down + 50).toBeCloseTo((68 + 610) / 2);
  });

  it("shows the top of what's taller than the room, and then stays", () => {
    const tall = box(700, 20, 350, 2000);
    const down = scrollFor(tall, CARD, PHONE);
    expect(700 - down).toBe(76);
    expect(scrollFor({ ...tall, top: 76 }, CARD, PHONE)).toBe(0);
  });

  it("goes back up to what's hidden behind the bar", () => {
    expect(scrollFor(box(-300, 20, 350, 100), CARD, PHONE)).toBeLessThan(-300);
  });
});

describe("the light", () => {
  it("leaves some room around it", () => {
    expect(lightOn(box(200, 400, 100, 40), CARD, DESKTOP)).toEqual(box(192, 392, 116, 56));
  });

  it("ends where the card begins on a phone, and at the edge of the screen", () => {
    expect(lightOn(box(76, 0, 390, 2000), CARD, PHONE)).toEqual(box(68, 4, 382, 542));
  });

  it("is off for what has gone out of sight", () => {
    expect(lightOn(box(-500, 20, 350, 100), CARD, PHONE)).toBeNull();
  });
});

describe("the card", () => {
  const inside = (light: Box | null, screen = DESKTOP) => {
    const { top, left } = placeCard(light, CARD, screen);
    expect(top).toBeGreaterThanOrEqual(12);
    expect(left).toBeGreaterThanOrEqual(0);
    expect(top + CARD.height).toBeLessThanOrEqual(screen.height - 12);
    expect(left + CARD.width).toBeLessThanOrEqual(screen.width);
    return { top, left };
  };

  it("goes below when there's room", () => {
    expect(inside(box(200, 400, 800, 200))).toEqual({ top: 412, left: 400 });
  });

  it("goes above something far down, and doesn't leave the screen on the right", () => {
    expect(inside(box(700, 1300, 100, 60))).toEqual({ top: 478, left: 1060 });
  });

  it("goes beside something tall", () => {
    expect(inside(box(70, 290, 280, 800))).toEqual({ top: 70, left: 582 });
    expect(inside(box(70, 1000, 400, 800))).toEqual({ top: 70, left: 620 });
  });

  it("goes into the corner when something fills the page", () => {
    expect(inside(box(10, 10, 1420, 880))).toEqual({ top: 678, left: 1060 });
  });

  it("is in the middle with nothing to point at, and at the bottom of a phone", () => {
    expect(inside(null)).toEqual({ top: 345, left: 536 });
    expect(inside(null, PHONE).top).toBe(622);
    expect(inside(box(80, 20, 350, 100), PHONE).top).toBe(622);
  });
});
