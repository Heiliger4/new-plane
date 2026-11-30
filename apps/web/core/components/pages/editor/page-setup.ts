/**
 * The paper a page can be laid out on (Pages layout), upright, in CSS pixels (96 per inch), with the size a PDF
 * export uses for it.
 */
export const PAGE_SIZES = [
  { key: "A3", label: "A3", hint: "29.7 × 42 cm", width: 1123, height: 1587 },
  { key: "A4", label: "A4", hint: "21 × 29.7 cm", width: 794, height: 1123 },
  { key: "A5", label: "A5", hint: "14.8 × 21 cm", width: 559, height: 794 },
  { key: "LETTER", label: "Letter", hint: "8.5 × 11 in", width: 816, height: 1056 },
  { key: "LEGAL", label: "Legal", hint: "8.5 × 14 in", width: 816, height: 1344 },
] as const;

export type TPageSize = (typeof PAGE_SIZES)[number]["key"];

export const DEFAULT_PAGE_SIZE: TPageSize = "A4";

export const pageSizeOf = (key: string | undefined) =>
  PAGE_SIZES.find((size) => size.key === key) ?? PAGE_SIZES.find((size) => size.key === DEFAULT_PAGE_SIZE)!;
