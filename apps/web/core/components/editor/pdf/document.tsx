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

/** The branded "user guide" layout: logos and a divider at the top, a title block on page 1, a footer below. */
export type TPdfGuide = {
  title: string;
  description?: string;
  version?: string;
  /** already formatted, e.g. "Dec 2, 2026" */
  updatedAt?: string;
  companyName: string;
  /** a data: URL (PNG) or nothing, when the name shows instead */
  companyLogo?: string | null;
  productName: string;
  productLogo?: string | null;
};

const GUIDE_MARGIN = 64;
const GUIDE_TEXT = "#5f5f5f";

/** A logo, or its name when there is no logo to draw. */
function Brand(props: { logo?: string | null; name: string; align: "left" | "right" }) {
  const { logo, name, align } = props;
  if (logo)
    return <Image src={logo} style={{ height: 28, maxWidth: 160, objectFit: "contain", objectPosition: align }} />;
  return <Text style={{ fontSize: 11, fontWeight: "semibold", color: "#171717", textAlign: align }}>{name}</Text>;
}

/** The company logo top-left, the product logo top-right, and a line under them, on every page. */
function GuideHeader(props: { guide: TPdfGuide }) {
  const { guide } = props;
  return (
    <View
      fixed
      style={{
        position: "absolute",
        top: 28,
        left: GUIDE_MARGIN,
        right: GUIDE_MARGIN,
        height: 40,
        paddingBottom: 8,
        flexDirection: "row",
        justifyContent: "space-between",
        alignItems: "center",
        borderBottomWidth: 1,
        borderBottomColor: "#d4d4d4",
        borderBottomStyle: "solid",
      }}
    >
      <Brand logo={guide.companyLogo} name={guide.companyName} align="left" />
      <Brand logo={guide.productLogo} name={guide.productName} align="right" />
    </View>
  );
}

/** "<Product> User Guide" and "Page X of Y" at the bottom of every page. */
function GuideFooter(props: { guide: TPdfGuide }) {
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
      <Text>{`${props.guide.productName} User Guide`}</Text>
      <Text render={({ pageNumber, totalPages }) => `Page ${pageNumber} of ${totalPages}`} />
    </View>
  );
}

/** Page 1: the guide's title, a short description, its version and when it was last updated. */
function GuideTitleBlock(props: { guide: TPdfGuide }) {
  const { title, description, version, updatedAt } = props.guide;
  const meta = [version ? `Version ${version}` : null, updatedAt ? `Last updated ${updatedAt}` : null]
    .filter(Boolean)
    .join("  ·  ");
  return (
    <View style={{ marginBottom: 20 }}>
      <Text style={{ fontSize: convertRemToPixel(1.6), fontWeight: "bold", color: "#171717" }}>{title}</Text>
      {description ? (
        <Text style={{ marginTop: 6, fontSize: convertRemToPixel(0.85), color: "#404040", lineHeight: 1.4 }}>
          {description}
        </Text>
      ) : null}
      {meta ? <Text style={{ marginTop: 8, fontSize: 9, color: GUIDE_TEXT }}>{meta}</Text> : null}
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
  /** the branded user guide layout (header, title block, footer with "Page X of Y"); a plain page without it */
  guide?: TPdfGuide | null;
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

/** The page's HTML cut at its page breaks, one piece per PDF page (empty pieces, e.g. two breaks in a row, kept out). */
export const splitAtPageBreaks = (content: string) => {
  const pieces = content.split(PAGE_BREAK).filter((piece) => piece.replace(/<p>\s*<\/p>/g, "").trim() !== "");
  return (pieces.length > 0 ? pieces : [content]).map((html, index) => ({ id: `page-${index + 1}`, html }));
};

export function PDFDocument(props: Props) {
  const { content, pageFormat, orientation = "portrait", pageNumbers, guide } = props;

  return (
    <Document title={guide?.title}>
      {splitAtPageBreaks(content).map((piece, index) => (
        <Page
          key={piece.id}
          size={pageFormat}
          orientation={orientation}
          style={
            guide
              ? {
                  backgroundColor: "#ffffff",
                  paddingTop: 96,
                  paddingBottom: 72,
                  paddingHorizontal: GUIDE_MARGIN,
                  fontFamily: "Inter",
                }
              : { backgroundColor: "#ffffff", padding: 64 }
          }
        >
          {guide && <GuideHeader guide={guide} />}
          {guide && index === 0 && <GuideTitleBlock guide={guide} />}
          <Html stylesheet={EDITOR_PDF_DOCUMENT_STYLESHEET} renderers={HEADING_RENDERERS}>
            {piece.html}
          </Html>
          {guide ? <GuideFooter guide={guide} /> : pageNumbers && <PageNumber numbers={pageNumbers} />}
        </Page>
      ))}
    </Document>
  );
}
