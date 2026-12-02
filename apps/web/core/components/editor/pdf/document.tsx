import type { ComponentProps, ReactNode } from "react";
import type { PageProps, Styles } from "@react-pdf/renderer";
import { Document, Font, Image, Page, StyleSheet, Text, View } from "@react-pdf/renderer";
import { Html } from "react-pdf-html";
// assets
import interBold from "@/app/assets/fonts/inter/bold.ttf?url";
import interHeavy from "@/app/assets/fonts/inter/heavy.ttf?url";
import interLight from "@/app/assets/fonts/inter/light.ttf?url";
import interMedium from "@/app/assets/fonts/inter/medium.ttf?url";
import interRegular from "@/app/assets/fonts/inter/regular.ttf?url";
import interSemibold from "@/app/assets/fonts/inter/semibold.ttf?url";
import interThin from "@/app/assets/fonts/inter/thin.ttf?url";
import interUltraBold from "@/app/assets/fonts/inter/ultrabold.ttf?url";
import interUltraLight from "@/app/assets/fonts/inter/ultralight.ttf?url";
// plane imports
import type { TEditorPageNumbers } from "@plane/editor";
import { convertRemToPixel } from "@plane/utils";

const EDITOR_PDF_FONT_FAMILY_STYLES: Styles = {
  "*:not(.courier, .courier-bold)": { fontFamily: "Inter" },
  ".courier": { fontFamily: "Courier" },
  ".courier-bold": { fontFamily: "Courier-Bold" },
};

const EDITOR_PDF_TYPOGRAPHY_STYLES: Styles = {
  // page title
  "h1.page-title": {
    fontSize: convertRemToPixel(1.6),
    fontWeight: "bold",
    marginTop: 0,
    marginBottom: convertRemToPixel(2),
  },
  // headings
  "h1:not(.page-title)": {
    fontSize: convertRemToPixel(1.4),
    fontWeight: "semibold",
    marginTop: convertRemToPixel(2),
    marginBottom: convertRemToPixel(0.25),
  },
  h2: {
    fontSize: convertRemToPixel(1.2),
    fontWeight: "semibold",
    marginTop: convertRemToPixel(1.4),
    marginBottom: convertRemToPixel(0.0625),
  },
  h3: {
    fontSize: convertRemToPixel(1.1),
    fontWeight: "semibold",
    marginTop: convertRemToPixel(1),
    marginBottom: convertRemToPixel(0.0625),
  },
  h4: {
    fontSize: convertRemToPixel(1),
    fontWeight: "semibold",
    marginTop: convertRemToPixel(1),
    marginBottom: convertRemToPixel(0.0625),
  },
  h5: {
    fontSize: convertRemToPixel(0.9),
    fontWeight: "semibold",
    marginTop: convertRemToPixel(1),
    marginBottom: convertRemToPixel(0.0625),
  },
  h6: {
    fontSize: convertRemToPixel(0.8),
    fontWeight: "semibold",
    marginTop: convertRemToPixel(1),
    marginBottom: convertRemToPixel(0.0625),
  },
  // paragraph
  "p:not(table p)": {
    fontSize: convertRemToPixel(0.8),
  },
  "p:not(ol p, ul p)": {
    marginTop: convertRemToPixel(0.25),
    marginBottom: convertRemToPixel(0.0625),
  },
};

const EDITOR_PDF_LIST_STYLES: Styles = {
  "ul, ol": {
    fontSize: convertRemToPixel(0.8),
    marginHorizontal: -20,
  },
  "ol p, ul p": {
    marginVertical: 0,
  },
  "ol li, ul li": {
    marginTop: convertRemToPixel(0.45),
  },
  "ul ul, ul ol, ol ol, ol ul": {
    marginVertical: 0,
  },
  "ul[data-type='taskList']": {
    position: "relative",
  },
  "div.input-checkbox": {
    position: "absolute",
    top: convertRemToPixel(0.15),
    left: -convertRemToPixel(1.2),
    height: convertRemToPixel(0.75),
    width: convertRemToPixel(0.75),
    borderWidth: "1.5px",
    borderStyle: "solid",
    borderRadius: convertRemToPixel(0.125),
  },
  "div.input-checkbox:not(.checked)": {
    backgroundColor: "#ffffff",
    borderColor: "#171717",
  },
  "div.input-checkbox.checked": {
    backgroundColor: "#3f76ff",
    borderColor: "#3f76ff",
  },
  "ul li[data-checked='true'] p": {
    color: "#a3a3a3",
  },
};

const EDITOR_PDF_CODE_STYLES: Styles = {
  // code block
  "[data-node-type='code-block']": {
    marginVertical: convertRemToPixel(0.5),
    padding: convertRemToPixel(1),
    borderRadius: convertRemToPixel(0.5),
    backgroundColor: "#f7f7f7",
    fontSize: convertRemToPixel(0.7),
  },
  // inline code block
  "[data-node-type='inline-code-block']": {
    margin: 0,
    paddingVertical: convertRemToPixel(0.25 / 4 + 0.25 / 8),
    paddingHorizontal: convertRemToPixel(0.375),
    border: "0.5px solid #e5e5e5",
    borderRadius: convertRemToPixel(0.25),
    backgroundColor: "#e8e8e8",
    color: "#f97316",
    fontSize: convertRemToPixel(0.7),
  },
};

const EDITOR_PDF_DOCUMENT_STYLESHEET = StyleSheet.create({
  ...EDITOR_PDF_FONT_FAMILY_STYLES,
  ...EDITOR_PDF_TYPOGRAPHY_STYLES,
  ...EDITOR_PDF_LIST_STYLES,
  ...EDITOR_PDF_CODE_STYLES,
  // quote block
  blockquote: {
    borderLeft: "3px solid gray",
    paddingLeft: convertRemToPixel(1),
    marginTop: convertRemToPixel(0.625),
    marginBottom: 0,
    marginHorizontal: 0,
  },
  // never wider than the page; the height follows the width, so the picture keeps its shape
  img: {
    marginVertical: convertRemToPixel(0.5),
    maxWidth: "100%",
    objectFit: "contain",
    borderRadius: convertRemToPixel(0.375),
  },
  // divider
  "div[data-type='horizontalRule']": {
    marginVertical: convertRemToPixel(1),
    height: 1,
    width: "100%",
    backgroundColor: "gray",
  },
  // mention block
  "[data-node-type='mention-block']": {
    margin: 0,
    color: "#3f76ff",
    backgroundColor: "#3f76ff33",
    paddingHorizontal: convertRemToPixel(0.375),
  },
  // table
  table: {
    marginTop: convertRemToPixel(0.5),
    marginBottom: convertRemToPixel(1),
    marginHorizontal: 0,
  },
  "table td": {
    padding: convertRemToPixel(0.625),
    border: "1px solid #e5e5e5",
  },
  "table p": {
    fontSize: convertRemToPixel(0.7),
  },
});

Font.register({
  family: "Inter",
  fonts: [
    { src: interThin, fontWeight: "thin" },
    { src: interThin, fontWeight: "thin", fontStyle: "italic" },
    { src: interUltraLight, fontWeight: "ultralight" },
    { src: interUltraLight, fontWeight: "ultralight", fontStyle: "italic" },
    { src: interLight, fontWeight: "light" },
    { src: interLight, fontWeight: "light", fontStyle: "italic" },
    { src: interRegular, fontWeight: "normal" },
    { src: interRegular, fontWeight: "normal", fontStyle: "italic" },
    { src: interMedium, fontWeight: "medium" },
    { src: interMedium, fontWeight: "medium", fontStyle: "italic" },
    { src: interSemibold, fontWeight: "semibold" },
    { src: interSemibold, fontWeight: "semibold", fontStyle: "italic" },
    { src: interBold, fontWeight: "bold" },
    { src: interBold, fontWeight: "bold", fontStyle: "italic" },
    { src: interUltraBold, fontWeight: "ultrabold" },
    { src: interUltraBold, fontWeight: "ultrabold", fontStyle: "italic" },
    { src: interHeavy, fontWeight: "heavy" },
    { src: interHeavy, fontWeight: "heavy", fontStyle: "italic" },
  ],
});

/**
 * A header and footer the person sets up for the PDF: an image or text on each side of the header (a line under it
 * if they like), a footer text and "Page X of Y". The first `coverPages` pages get no page number, and the numbering
 * still counts them (the page after one cover is page 2); they can also go without the header and footer.
 */
export type TPdfHeaderFooter = {
  /** data: URLs (PNG), or null for none */
  leftImage?: string | null;
  leftText?: string;
  /** how high each image is drawn, in points (28 when not set) */
  leftImageSize?: number;
  rightImageSize?: number;
  rightImage?: string | null;
  rightText?: string;
  divider: boolean;
  footerText?: string;
  pageNumbers: boolean;
  coverPages: number;
  hideOnCover: boolean;
};

const GUIDE_MARGIN = 64;
const GUIDE_TEXT = "#5f5f5f";

const hasHeader = (layout: TPdfHeaderFooter) =>
  !!(layout.leftImage || layout.leftText?.trim() || layout.rightImage || layout.rightText?.trim());
const hasFooter = (layout: TPdfHeaderFooter) => !!(layout.footerText?.trim() || layout.pageNumbers);

/** One side of the header: its image, or its text. */
const DEFAULT_HEADER_IMAGE_SIZE = 28;
const HEADER_TOP = 28;

/** How tall the header is: its tallest image (or a line of text), and the space above its line. */
const headerHeight = (layout: TPdfHeaderFooter) =>
  Math.max(
    16,
    layout.leftImage ? (layout.leftImageSize ?? DEFAULT_HEADER_IMAGE_SIZE) : 0,
    layout.rightImage ? (layout.rightImageSize ?? DEFAULT_HEADER_IMAGE_SIZE) : 0
  ) + 8;

function HeaderSide(props: { image?: string | null; text?: string; size?: number; align: "left" | "right" }) {
  const { image, text, size = DEFAULT_HEADER_IMAGE_SIZE, align } = props;
  if (image)
    return (
      <Image src={image} style={{ height: size, maxWidth: size * 8, objectFit: "contain", objectPosition: align }} />
    );
  return (
    <Text style={{ fontSize: 10, fontWeight: "semibold", color: "#171717", textAlign: align, maxWidth: 220 }}>
      {text?.trim() ?? ""}
    </Text>
  );
}

/** The header on every page (not on the cover pages when they go without). */
function PdfHeader(props: { layout: TPdfHeaderFooter }) {
  const { layout } = props;
  // drawn as it is on every page: react-pdf loads no image inside a per-page `render`, so the logos would be lost
  return (
    <View
      fixed
      style={{
        position: "absolute",
        top: HEADER_TOP,
        left: GUIDE_MARGIN,
        right: GUIDE_MARGIN,
        height: headerHeight(layout),
        paddingBottom: 8,
        flexDirection: "row",
        justifyContent: "space-between",
        alignItems: "center",
        ...(layout.divider
          ? { borderBottomWidth: 1, borderBottomColor: "#d4d4d4", borderBottomStyle: "solid" as const }
          : {}),
      }}
    >
      <HeaderSide image={layout.leftImage} text={layout.leftText} size={layout.leftImageSize} align="left" />
      <HeaderSide image={layout.rightImage} text={layout.rightText} size={layout.rightImageSize} align="right" />
    </View>
  );
}

/** A white sheet over the header and footer on the cover pages, when they go without them (drawn after both). */
function CoverMask(props: { layout: TPdfHeaderFooter }) {
  const { layout } = props;
  if (!layout.hideOnCover || layout.coverPages < 1) return null;
  const blank = (top: boolean) => {
    // over the whole header (its images may be tall) or the footer
    const height = top ? HEADER_TOP + headerHeight(layout) + 4 : 80;
    return (
      <View
        fixed
        style={{ position: "absolute", left: 0, right: 0, ...(top ? { top: 0 } : { bottom: 0 }), height }}
        render={({ pageNumber }) =>
          pageNumber <= layout.coverPages ? <View style={{ height, backgroundColor: "#ffffff" }} /> : null
        }
      />
    );
  };
  return (
    <>
      {blank(true)}
      {blank(false)}
    </>
  );
}

/** The footer text and "Page X of Y" (the cover pages count but show no number). */
function PdfFooter(props: { layout: TPdfHeaderFooter }) {
  const { layout } = props;
  const hidden = (pageNumber: number) => layout.hideOnCover && pageNumber <= layout.coverPages;
  return (
    <View
      fixed
      style={{
        position: "absolute",
        bottom: 28,
        left: GUIDE_MARGIN,
        right: GUIDE_MARGIN,
        flexDirection: "row",
        justifyContent: "space-between",
        fontSize: 9,
        color: GUIDE_TEXT,
      }}
    >
      <Text render={({ pageNumber }) => (hidden(pageNumber) ? "" : (layout.footerText?.trim() ?? ""))} />
      <Text
        render={({ pageNumber, totalPages }) =>
          // the cover pages count (the page after one cover is page 2); they only show no number
          layout.pageNumbers && pageNumber > layout.coverPages ? `Page ${pageNumber} of ${totalPages}` : ""
        }
      />
    </View>
  );
}

/**
 * A heading never ends a page on its own: it moves to the next page with what follows it (its explanation and
 * screenshot), as long as that fits within the next ~150pt.
 */
function KeepWithNext(props: { style?: ComponentProps<typeof View>["style"]; children?: ReactNode }) {
  return (
    <View style={props.style} wrap={false} minPresenceAhead={150}>
      {props.children}
    </View>
  );
}

const HEADING_RENDERERS = {
  h1: KeepWithNext,
  h2: KeepWithNext,
  h3: KeepWithNext,
  h4: KeepWithNext,
  h5: KeepWithNext,
  h6: KeepWithNext,
} as unknown as ComponentProps<typeof Html>["renderers"];

type Props = {
  content: string;
  /** the person's own header and footer (images, texts, "Page X of Y", cover pages); a plain page without it */
  headerFooter?: TPdfHeaderFooter | null;
  pageFormat: PageProps["size"];
  /** as the page is laid out in the editor */
  orientation?: PageProps["orientation"];
  /** each page's number in its top or bottom margin, as in the editor */
  pageNumbers?: TEditorPageNumbers | null;
};

/** A page's number in its margin, on every PDF page. */
function PageNumber(props: { numbers: TEditorPageNumbers }) {
  const { position, align, startPage = 1 } = props.numbers;
  return (
    <Text
      fixed
      style={{
        position: "absolute",
        [position === "top" ? "top" : "bottom"]: 28,
        left: 64,
        right: 64,
        textAlign: align,
        fontSize: 9,
        color: "#5f5f5f",
      }}
      // numbering starts on `startPage` with 1; the pages before it show none
      render={({ pageNumber }) => (pageNumber >= startPage ? `${pageNumber - startPage + 1}` : "")}
    />
  );
}

// a page break in the page (the editor's pageBreak block): what follows starts on a new PDF page
const PAGE_BREAK = /<div\b[^>]*data-type=["']pageBreak["'][^>]*>\s*<\/div>/gi;

// the editor's named colors (packages/editor/src/styles/variables.css; the light theme's backgrounds, for paper)
const EDITOR_TEXT_COLORS: Record<string, string> = {
  gray: "#5c5e63",
  peach: "#ff5b59",
  pink: "#f65385",
  orange: "#fd9038",
  green: "#0fc27b",
  "light-blue": "#17bee9",
  "dark-blue": "#266df0",
  purple: "#9162f9",
};
const EDITOR_BACKGROUND_COLORS: Record<string, string> = {
  gray: "#d6d6d8",
  peach: "#ffd5d7",
  pink: "#fdd4e3",
  orange: "#ffe3cd",
  green: "#c3f0de",
  "light-blue": "#c5eff9",
  "dark-blue": "#c9dafb",
  purple: "#e3d8fd",
};
const COLORED_TAG = /<([a-z][a-z0-9]*)(\s[^>]*?data-(?:text|background)-color=[^>]*?)(\/?)>/gi;

/**
 * Text and highlight colors as the PDF can draw them. The editor marks colored text (in headings, paragraphs, table
 * cells...) with data-text-color / data-background-color and a color name that only its stylesheet knows; here each
 * becomes an inline color. Custom colors already carry their own inline style and keep it.
 */
export const withPrintColors = (html: string) =>
  html.replace(COLORED_TAG, (tag, name: string, attributes: string, selfClosing: string) => {
    const text = /data-text-color=["']([^"']+)["']/i.exec(attributes)?.[1];
    const background = /data-background-color=["']([^"']+)["']/i.exec(attributes)?.[1];
    const added = [
      text && EDITOR_TEXT_COLORS[text] ? `color: ${EDITOR_TEXT_COLORS[text]}` : null,
      background && EDITOR_BACKGROUND_COLORS[background]
        ? `background-color: ${EDITOR_BACKGROUND_COLORS[background]}`
        : null,
    ].filter(Boolean);
    if (added.length === 0) return tag;
    const style = /\sstyle=["']([^"']*)["']/i.exec(attributes);
    const merged = style
      ? attributes.replace(
          style[0],
          ` style="${[style[1].trim().replace(/;$/, ""), ...added].filter(Boolean).join("; ")}"`
        )
      : `${attributes} style="${added.join("; ")}"`;
    return `<${name}${merged}${selfClosing}>`;
  });

// an empty paragraph (an empty line in the page), with or without a <br> or attributes
const EMPTY_PARAGRAPH = /<p(\s[^>]*)?>\s*(?:<br\s*\/?>)?\s*<\/p>/gi;
const TRAILING_EMPTY_PARAGRAPHS = /(?:\s*<p(?:\s[^>]*)?>\s*(?:<br\s*\/?>)?\s*<\/p>)+\s*$/i;

/**
 * The page's HTML cut at its page breaks, one piece per PDF page (empty pieces, e.g. two breaks in a row, kept out).
 * Empty lines keep their height, as in the editor (someone may space a cover's title down the page with them), but
 * the empty lines that end a page are dropped: they would only spill onto a blank next page.
 */
export const splitAtPageBreaks = (content: string) => {
  const pieces = content
    .split(PAGE_BREAK)
    .map((piece) => piece.replace(TRAILING_EMPTY_PARAGRAPHS, ""))
    .filter((piece) => piece.replace(EMPTY_PARAGRAPH, "").trim() !== "");
  return (pieces.length > 0 ? pieces : [content]).map((html, index) => ({
    id: `page-${index + 1}`,
    html: html.replace(EMPTY_PARAGRAPH, (_match, attributes = "") => `<p${attributes}>&nbsp;</p>`),
  }));
};

/**
 * The page's HTML with a page break wherever the editor starts a new sheet on its own (where a sheet is full), so the
 * PDF's pages end where the editor's do. `starts` are the indexes of the top-level blocks that begin a new sheet;
 * when the HTML's blocks don't line up with the editor's (`blockCount`), it is left as it is.
 */
export const withEditorPageBreaks = (html: string, starts: number[], blockCount: number) => {
  if (starts.length === 0) return html;
  const doc = new DOMParser().parseFromString(html, "text/html");
  const blocks = Array.from(doc.body.children);
  if (blocks.length !== blockCount) return html;
  for (const start of starts) {
    const block = blocks[start];
    if (!block) continue;
    const pageBreak = doc.createElement("div");
    pageBreak.setAttribute("data-type", "pageBreak");
    block.before(pageBreak);
  }
  return doc.body.innerHTML;
};

export function PDFDocument(props: Props) {
  const { content, pageFormat, orientation = "portrait", pageNumbers, headerFooter } = props;
  const printable = withPrintColors(content);
  const withHeader = !!headerFooter && hasHeader(headerFooter);
  const withFooter = !!headerFooter && hasFooter(headerFooter);

  return (
    <Document>
      {splitAtPageBreaks(printable).map((piece) => (
        <Page
          key={piece.id}
          size={pageFormat}
          orientation={orientation}
          style={{
            backgroundColor: "#ffffff",
            // the page's text starts below the header, however big its images are
            paddingTop: withHeader ? Math.max(96, HEADER_TOP + headerHeight(headerFooter) + 20) : GUIDE_MARGIN,
            paddingBottom: withFooter ? 72 : GUIDE_MARGIN,
            paddingHorizontal: GUIDE_MARGIN,
            // the header and footer in the same font as the page
            fontFamily: "Inter",
          }}
        >
          {headerFooter && withHeader && <PdfHeader layout={headerFooter} />}
          <Html stylesheet={EDITOR_PDF_DOCUMENT_STYLESHEET} renderers={HEADING_RENDERERS}>
            {piece.html}
          </Html>
          {headerFooter
            ? withFooter && <PdfFooter layout={headerFooter} />
            : pageNumbers && <PageNumber numbers={pageNumbers} />}
          {headerFooter && <CoverMask layout={headerFooter} />}
        </Page>
      ))}
    </Document>
  );
}
