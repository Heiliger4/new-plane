import { Fragment, useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { observer } from "mobx-react";
// plane imports
import type { TPageHeaderFooter } from "@plane/types";
import { cn } from "@plane/utils";
// store
import type { TPageInstance } from "@/store/pages/base-page";
// local
import type { THeaderFooterPart } from "./editor-modal";
import { HeaderFooterEditorModal } from "./editor-modal";
import { DEFAULT_IMAGE_SIZE } from "./utils";

type TSheetPage = { top: number; bottom: number };
/** `scale`: on-screen pixels per point of the page, so a header image is drawn as big as it will print */
type TGeometry = { sheet: HTMLElement; margin: number; scale: number; pages: TSheetPage[] };

const SHEET_SELECTOR = ".frame-renderer.paged-layout";
const DOCUMENT_SELECTOR = ".editor-container.document-editor .ProseMirror";
const GAP_SELECTOR = ":scope > .editor-page-gap, :scope > .editor-page-break";

/**
 * Where each page of the sheet is, from the top of the sheet: the editor draws a gap between two pages (the rest of
 * the page above and its bottom margin, a grey band, the next page's top margin), so every gap ends one page and
 * starts the next.
 */
const measure = (container: HTMLElement): TGeometry | null => {
  const sheet = container.querySelector<HTMLElement>(SHEET_SELECTOR);
  const root = sheet?.querySelector<HTMLElement>(DOCUMENT_SELECTOR);
  if (!sheet || !root) return null;
  const style = getComputedStyle(sheet);
  const margin = parseFloat(style.paddingTop) || 0;
  // the sheet's paper width in CSS pixels (96 per inch) is 4/3 of it in points
  const paperWidth = parseFloat(style.getPropertyValue("--sheet-width")) || 794;
  const scale = sheet.offsetWidth / (paperWidth * 0.75);
  const sheetTop = sheet.getBoundingClientRect().top;
  const pages: TSheetPage[] = [];
  let top = 0;
  for (const gap of Array.from(root.querySelectorAll<HTMLElement>(GAP_SELECTOR))) {
    const rect = gap.getBoundingClientRect();
    const sheetGap = parseFloat(getComputedStyle(gap).getPropertyValue("--sheet-gap")) || 20;
    const gapTop = rect.top - sheetTop;
    pages.push({ top, bottom: gapTop + rect.height - margin - sheetGap });
    top = gapTop + rect.height - margin;
  }
  pages.push({ top, bottom: sheet.offsetHeight });
  return { sheet, margin, scale, pages };
};

function HeaderSide(props: { image: string | null; text: string; height: number; align: "left" | "right" }) {
  const { image, text, height, align } = props;
  if (image)
    return (
      <img
        src={image}
        alt=""
        className={cn("object-contain", { "ml-auto": align === "right" })}
        style={{ height, maxWidth: height * 8 }}
      />
    );
  return <span className="truncate text-12 font-medium text-primary">{text}</span>;
}

/** A margin you can double-click (when the page can be edited) to edit what is in it. */
function MarginZone(props: {
  top: number;
  height: number;
  margin: number;
  label: string;
  editable: boolean;
  onEdit: () => void;
  children?: React.ReactNode;
  className?: string;
}) {
  const { top, height, margin, label, editable, onEdit, children, className } = props;
  return (
    // oxlint-disable-next-line jsx_a11y/no-static-element-interactions
    <div
      className={cn(
        "group/margin absolute flex items-center",
        editable && "cursor-pointer rounded-sm hover:outline hover:outline-1 hover:outline-subtle hover:outline-dashed",
        className
      )}
      style={{ top, height, left: margin, right: margin }}
      title={editable ? `Double-click to edit the ${label}` : undefined}
      onDoubleClick={editable ? onEdit : undefined}
    >
      {children}
    </div>
  );
}

/**
 * The page's header and footer in the top and bottom margin of every page of the sheet, as they will be in its PDF.
 * Double-clicking a top margin opens the header editor, a bottom margin the footer editor; what is saved is on every
 * page, for everyone.
 */
export const PageHeaderFooterOverlay = observer(function PageHeaderFooterOverlay(props: {
  container: HTMLElement | null;
  page: TPageInstance;
  editable: boolean;
}) {
  const { container, page, editable } = props;
  const [geometry, setGeometry] = useState<TGeometry | null>(null);
  const [editing, setEditing] = useState<THeaderFooterPart | null>(null);
  const headerFooter: TPageHeaderFooter | null = page.view_props?.header_footer ?? null;

  const update = useCallback(() => {
    if (!container) return;
    const next = measure(container);
    // only when something moved (drawing the margins changes the sheet too, which must not loop)
    setGeometry((current) =>
      current &&
      next &&
      current.sheet === next.sheet &&
      current.margin === next.margin &&
      Math.abs(current.scale - next.scale) < 0.001 &&
      current.pages.length === next.pages.length &&
      current.pages.every(
        (sheetPage, index) =>
          Math.abs(sheetPage.top - next.pages[index].top) < 0.5 &&
          Math.abs(sheetPage.bottom - next.pages[index].bottom) < 0.5
      )
        ? current
        : next
    );
  }, [container]);

  // the pages move as the content changes, images load and the window is resized
  useEffect(() => {
    if (!container) return;
    let frame = 0;
    const schedule = () => {
      if (!frame)
        frame = requestAnimationFrame(() => {
          frame = 0;
          update();
        });
    };
    const resize = new ResizeObserver(schedule);
    const mutations = new MutationObserver(schedule);
    resize.observe(container);
    mutations.observe(container, { childList: true, subtree: true, attributes: true, attributeFilter: ["style"] });
    schedule();
    return () => {
      if (frame) cancelAnimationFrame(frame);
      resize.disconnect();
      mutations.disconnect();
    };
  }, [container, update]);

  // the footer's "Page X of Y" stands in for the sheet's own page numbers
  const ownNumbers = !!headerFooter?.page_numbers;
  useEffect(() => {
    const sheet = geometry?.sheet;
    if (!sheet) return;
    if (ownNumbers) sheet.setAttribute("data-own-page-numbers", "");
    else sheet.removeAttribute("data-own-page-numbers");
    return () => sheet.removeAttribute("data-own-page-numbers");
  }, [geometry?.sheet, ownNumbers]);

  if (!geometry) return null;
  const { sheet, margin, scale, pages } = geometry;
  const covers = headerFooter?.cover_pages ?? 0;
  // each header image as big as it prints, as far as the margin holds it
  // the header keeps clear of the sheet's edge and of the text below it
  const inset = Math.max(8, margin * 0.15);
  const room = margin - 2 * inset;
  const imageHeight = (image: string | null, size: number | undefined) =>
    image ? Math.min((size ?? DEFAULT_IMAGE_SIZE) * scale, room - 8) : 0;
  const leftHeight = imageHeight(headerFooter?.left_image ?? null, headerFooter?.left_image_size);
  const rightHeight = imageHeight(headerFooter?.right_image ?? null, headerFooter?.right_image_size);
  const zoneHeight = Math.max(24, margin * 0.6);
  const headerHeight = Math.min(room, Math.max(Math.min(zoneHeight, room), leftHeight + 8, rightHeight + 8));

  return (
    <>
      {createPortal(
        <div className="pointer-events-none absolute inset-0 z-[1]">
          {pages.map((sheetPage, index) => {
            const isCover = index < covers;
            const hidden = !headerFooter || (isCover && headerFooter.hide_on_cover);
            return (
              // oxlint-disable-next-line react/no-array-index-key
              <Fragment key={index}>
                <MarginZone
                  top={sheetPage.top + inset + (room - headerHeight) / 2}
                  height={headerHeight}
                  margin={margin}
                  label="header"
                  editable={editable}
                  onEdit={() => setEditing("header")}
                  className={cn("pointer-events-auto justify-between gap-4", {
                    "border-b border-subtle": !hidden && headerFooter?.divider,
                  })}
                >
                  {!hidden && headerFooter && (
                    <>
                      <HeaderSide
                        image={headerFooter.left_image}
                        text={headerFooter.left_text}
                        height={leftHeight}
                        align="left"
                      />
                      <HeaderSide
                        image={headerFooter.right_image}
                        text={headerFooter.right_text}
                        height={rightHeight}
                        align="right"
                      />
                    </>
                  )}
                </MarginZone>
                <MarginZone
                  top={sheetPage.bottom - margin + (margin - zoneHeight) / 2}
                  height={zoneHeight}
                  margin={margin}
                  label="footer"
                  editable={editable}
                  onEdit={() => setEditing("footer")}
                  className="pointer-events-auto justify-between gap-4 text-11 text-tertiary"
                >
                  {!hidden && headerFooter && (
                    <>
                      <span className="truncate">{headerFooter.footer_text}</span>
                      <span className="flex-shrink-0">
                        {headerFooter.page_numbers && !isCover ? `Page ${index + 1} of ${pages.length}` : ""}
                      </span>
                    </>
                  )}
                </MarginZone>
              </Fragment>
            );
          })}
        </div>,
        sheet
      )}
      <HeaderFooterEditorModal page={page} part={editing} onClose={() => setEditing(null)} />
    </>
  );
});
