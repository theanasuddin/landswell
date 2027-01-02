export type Box = { top: number; left: number; width: number; height: number };
export type Size = { width: number; height: number };
export type Point = { top: number; left: number };

/** Between the light and what it falls on, and between the card and everything else. */
const AROUND = 8;
const GAP = 12;
/** As high as the bar on top of every page on a phone. */
const BAR = 56;
/** Narrower than this, the card lies at the bottom, where a thumb is. */
const PHONE = 640;

const isPhone = (screen: Size) => screen.width < PHONE;

/** The part of the screen where something can be pointed at. */
function room(card: Size, screen: Size): { top: number; bottom: number } {
  return {
    top: BAR + GAP,
    bottom: isPhone(screen) ? screen.height - card.height - 2 * GAP : screen.height - GAP,
  };
}

/** How far to scroll so that it's in sight, and not behind the card. */
export function scrollFor(target: Box, card: Size, screen: Size): number {
  const { top, bottom } = room(card, screen);
  if (target.top - AROUND >= top && target.top + target.height + AROUND <= bottom) return 0;
  const spare = bottom - top - target.height;
  return Math.round(target.top - top - Math.max(AROUND, spare / 2));
}

/** What gets the light: the target with some room around it, as far as it's on the screen. */
export function lightOn(target: Box, card: Size, screen: Size): Box | null {
  const top = Math.max(AROUND / 2, target.top - AROUND);
  const left = Math.max(AROUND / 2, target.left - AROUND);
  const right = Math.min(screen.width - AROUND / 2, target.left + target.width + AROUND);
  const bottom = Math.min(room(card, screen).bottom, target.top + target.height + AROUND);
  return bottom > top && right > left ? { top, left, width: right - left, height: bottom - top } : null;
}

const between = (least: number, value: number, most: number) => Math.max(least, Math.min(value, most));

/** Where the card goes: below what it's about, above it or beside it, whatever there's room for. */
export function placeCard(light: Box | null, card: Size, screen: Size): Point {
  const lowest = screen.height - card.height - GAP;
  const middle = Math.max(GAP, (screen.width - card.width) / 2);
  if (isPhone(screen)) return { top: lowest, left: middle };
  if (!light) return { top: Math.max(GAP, (screen.height - card.height) / 2), left: middle };

  const rightmost = screen.width - card.width - GAP;
  const beside = { top: between(GAP, light.top, lowest), left: between(GAP, light.left, rightmost) };
  const below = light.top + light.height + GAP;
  const above = light.top - card.height - GAP;
  const toTheRight = light.left + light.width + GAP;
  const toTheLeft = light.left - card.width - GAP;
  if (below <= lowest) return { top: below, left: beside.left };
  if (above >= GAP) return { top: above, left: beside.left };
  if (toTheRight <= rightmost) return { top: beside.top, left: toTheRight };
  if (toTheLeft >= GAP) return { top: beside.top, left: toTheLeft };
  return { top: lowest, left: rightmost };
}
