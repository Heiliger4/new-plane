/**
 * The Eaglelion palette (eaglelionsystems.com), as "r,g,b" triples so they can be used with any alpha:
 * `rgba(${BRAND.maroon},0.2)`. The app-wide accent (buttons, links...) is the maroon via the theme tokens;
 * these are for the decorative colours on the home page, analytics and dashboards.
 */
export const BRAND = {
  /** the signature maroon, #A03A43 */
  maroon: "160,58,67",
  /** a lighter maroon that reads well on dark backgrounds */
  rose: "205,104,112",
  /** the deep maroon of the logo's shadows */
  wine: "112,30,38",
  /** the rust red from the website's headings, #93291E */
  rust: "147,41,30",
  /** the gold of the eagle in the logo */
  gold: "201,162,39",
  /** a soft gold for highlights */
  sand: "226,190,120",
  /** warm bronze, between gold and rust */
  bronze: "176,110,60",
} as const;

export const rgb = (triple: string, alpha = 1) => (alpha === 1 ? `rgb(${triple})` : `rgba(${triple},${alpha})`);

/** Colours that tell items apart (teamspaces, insight tiles), all from the brand. */
export const BRAND_SERIES = [BRAND.maroon, BRAND.gold, BRAND.rust, BRAND.sand, BRAND.bronze, BRAND.rose, BRAND.wine];

/** The brand gold as text: a deeper gold on light backgrounds so it stays readable, the bright gold on dark. */
export const GOLD_TEXT = "text-[rgb(150,110,20)] dark:text-[rgb(201,162,39)]";
