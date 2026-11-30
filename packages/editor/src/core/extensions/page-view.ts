import { Extension } from "@tiptap/core";
import type { Node as ProseMirrorNode } from "@tiptap/pm/model";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import type { EditorView } from "@tiptap/pm/view";
import { Decoration, DecorationSet } from "@tiptap/pm/view";
// constants
import { CORE_EXTENSIONS } from "@/constants/extension";

/** The gap the editor draws where a page is full (a manual page break draws the same gap). */
export const PAGE_GAP_CLASS = "editor-page-gap";
const MANUAL_BREAK_CLASS = "editor-page-break";
/** the white space that fills the last page to its whole height */
const LAST_PAGE_CLASS = "editor-page-fill";
/** The A4 sheet the page is drawn on (Pages layout); without it the page is pageless and has no drawn pages */
const SHEET_SELECTOR = ".frame-renderer.paged-layout";

const pageViewKey = new PluginKey<DecorationSet>("pageView");

/** The height of the page breaks and gaps above `element`, which aren't part of the page's content. */
const breaksAbove = (gaps: HTMLElement[], element: HTMLElement) => {
  const top = element.getBoundingClientRect().top;
  return gaps.reduce((sum, gap) => {
    const rect = gap.getBoundingClientRect();
    if (rect.bottom > top + 0.5) return sum;
    const style = getComputedStyle(gap);
    return sum + rect.height + parseFloat(style.marginTop) + parseFloat(style.marginBottom);
  }, 0);
};

type TPageEnd = {
  /** where the next page starts: before this block, or at the manual page break */
  pos: number;
  /** the page's unused height (it ends early), drawn white so every page is a whole A4 page */
  rest: number;
  /** a manual page break (its node is decorated) rather than a page that filled up */
  manualSize?: number;
  /** the end of the last page */
  last?: boolean;
};

/**
 * Where pages end: before the first block that no longer fits on the page, or at a manual page break. A block taller
 * than a page stays whole (it runs on to the next page).
 */
const pageEnds = (view: EditorView): TPageEnd[] => {
  const root = view.dom as HTMLElement;
  const sheet = root.closest<HTMLElement>(SHEET_SELECTOR);
  if (!sheet) return [];
  const style = getComputedStyle(sheet);
  const sheetWidth = parseFloat(style.getPropertyValue("--sheet-width"));
  const sheetHeight = parseFloat(style.getPropertyValue("--sheet-height"));
  const margin = parseFloat(style.paddingTop);
  if (!sheetWidth || !sheetHeight || sheet.offsetWidth <= 0) return [];
  // the writing area of one page: the sheet's height at its drawn width, less the top and bottom margins
  const pageHeight = (sheet.offsetWidth * sheetHeight) / sheetWidth - 2 * margin;
  if (pageHeight <= 0) return [];
  // the first page starts with the title, which is on the sheet too
  const rootTop = sheet.getBoundingClientRect().top + margin;
  const gaps = Array.from(
    root.querySelectorAll<HTMLElement>(`.${PAGE_GAP_CLASS}, .${MANUAL_BREAK_CLASS}, .${LAST_PAGE_CLASS}`)
  );

  const ends: TPageEnd[] = [];
  let pageStart = 0;
  let contentBottom = 0;
  view.state.doc.forEach((node: ProseMirrorNode, offset: number) => {
    const element = view.nodeDOM(offset);
    if (!(element instanceof HTMLElement)) return;
    const rect = element.getBoundingClientRect();
    // where it would be without the page ends drawn above it
    const top = rect.top - rootTop - breaksAbove(gaps, element);
    if (node.type.name === CORE_EXTENSIONS.PAGE_BREAK) {
      ends.push({ pos: offset, rest: Math.max(0, pageStart + pageHeight - top), manualSize: node.nodeSize });
      pageStart = top;
      return;
    }
    const bottom = top + rect.height;
    contentBottom = bottom;
    if (bottom - pageStart > pageHeight && top > pageStart + 1) {
      ends.push({ pos: offset, rest: Math.max(0, pageStart + pageHeight - top) });
      pageStart = top;
    }
    // a block longer than a page: the next page starts where it ends up
    while (bottom - pageStart > pageHeight) pageStart += pageHeight;
  });
  ends.push({
    pos: view.state.doc.content.size,
    rest: Math.max(0, pageStart + pageHeight - contentBottom),
    last: true,
  });
  return ends;
};

// the page numbers are part of each key: a page added above renumbers the ones below
const keyOf = (end: TPageEnd, index: number) =>
  `${end.last ? "fill" : end.manualSize ? "break" : "gap"}-${end.pos}-${Math.round(end.rest)}-${index + 1}`;

const gapWidget = (rest: number, className: string, pageBefore: number) => () => {
  const element = document.createElement("div");
  element.className = className;
  element.setAttribute("contenteditable", "false");
  element.setAttribute("aria-hidden", "true");
  element.style.setProperty("--page-rest", `${Math.round(rest)}px`);
  // the page that ends here and the one after it, for page numbers
  element.dataset.pageBefore = `${pageBefore}`;
  element.dataset.pageAfter = `${pageBefore + 1}`;
  return element;
};

const decorationsFor = (view: EditorView, ends: TPageEnd[]) =>
  DecorationSet.create(
    view.state.doc,
    // the page that ends here is number index + 1; its gap also holds the next page's top margin
    ends.map((end, index) =>
      end.manualSize
        ? Decoration.node(
            end.pos,
            end.pos + end.manualSize,
            {
              style: `--page-rest: ${Math.round(end.rest)}px`,
              "data-page-before": `${index + 1}`,
              "data-page-after": `${index + 2}`,
            },
            { key: keyOf(end, index) }
          )
        : Decoration.widget(end.pos, gapWidget(end.rest, end.last ? LAST_PAGE_CLASS : PAGE_GAP_CLASS, index + 1), {
            side: end.last ? 1 : -1,
            key: keyOf(end, index),
          })
    )
  );

/**
 * Pages in the page editor, like Google Docs: in the Pages layout the page sits on an A4 sheet (portrait or
 * landscape), and wherever the content fills a page the end of that page, a gap and the top of the next one are
 * drawn. It is only drawn (nothing is added to the page); it moves as the content changes, and manual page breaks
 * start a new page too.
 */
export const PageViewExtension = Extension.create({
  name: "pageView",

  addProseMirrorPlugins() {
    return [
      new Plugin<DecorationSet>({
        key: pageViewKey,
        state: {
          init: () => DecorationSet.empty,
          apply: (tr, decorations) => tr.getMeta(pageViewKey) ?? decorations.map(tr.mapping, tr.doc),
        },
        props: {
          decorations: (state) => pageViewKey.getState(state),
        },
        view: (view) => {
          let frame = 0;
          const measure = () => {
            frame = 0;
            if (!view.dom.isConnected) return;
            const ends = pageEnds(view);
            const current = (pageViewKey.getState(view.state) ?? DecorationSet.empty)
              .find()
              .map((decoration) => (decoration.spec as { key?: string }).key)
              .join(",");
            // the sheet knows its page count (for the last page's number)
            const sheet = (view.dom as HTMLElement).closest<HTMLElement>(SHEET_SELECTOR);
            if (sheet) sheet.dataset.pages = `${ends.length}`;
            if (current === ends.map((end, index) => keyOf(end, index)).join(",")) return;
            view.dispatch(
              view.state.tr.setMeta(pageViewKey, decorationsFor(view, ends)).setMeta("addToHistory", false)
            );
          };
          const schedule = () => {
            if (!frame) frame = requestAnimationFrame(measure);
          };
          // the content's height changes when it is typed, when images load and when the window is resized
          const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
          observer?.observe(view.dom);
          schedule();
          return {
            update: (updated, previous) => {
              if (!previous.doc.eq(updated.state.doc)) schedule();
            },
            destroy: () => {
              if (frame) cancelAnimationFrame(frame);
              observer?.disconnect();
            },
          };
        },
      }),
    ];
  },
});
