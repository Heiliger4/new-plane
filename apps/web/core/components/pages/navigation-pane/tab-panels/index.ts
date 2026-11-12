export type TPageNavigationPaneTab = "outline" | "info" | "assets" | "documents";

export const PAGE_NAVIGATION_PANE_TABS_LIST: Record<
  TPageNavigationPaneTab,
  {
    key: TPageNavigationPaneTab;
    i18n_label: string;
    /** shown instead of the translation, for tabs this fork added */
    label?: string;
  }
> = {
  outline: {
    key: "outline",
    i18n_label: "page_navigation_pane.tabs.outline.label",
  },
  info: {
    key: "info",
    i18n_label: "page_navigation_pane.tabs.info.label",
  },
  assets: {
    key: "assets",
    i18n_label: "page_navigation_pane.tabs.assets.label",
  },
  // documents attached to the page (PDF, Word, Excel, ...), beside its content
  documents: {
    key: "documents",
    i18n_label: "page_navigation_pane.tabs.documents.label",
    label: "Documents",
  },
};

export const ORDERED_PAGE_NAVIGATION_TABS_LIST: {
  key: TPageNavigationPaneTab;
  i18n_label: string;
  label?: string;
}[] = [
  PAGE_NAVIGATION_PANE_TABS_LIST.outline,
  PAGE_NAVIGATION_PANE_TABS_LIST.info,
  PAGE_NAVIGATION_PANE_TABS_LIST.assets,
  PAGE_NAVIGATION_PANE_TABS_LIST.documents,
];
