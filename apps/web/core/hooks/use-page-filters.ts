import { useCallback, useMemo } from "react";
// plane editor
import type { TEditorFontSize, TEditorFontStyle, TEditorPageNumbers, TEditorPageOrientation } from "@plane/editor";
// hooks
import useLocalStorage from "@/hooks/use-local-storage";
// local
import type { TPageSize } from "@/components/pages/editor/page-setup";
import { DEFAULT_PAGE_SIZE } from "@/components/pages/editor/page-setup";

export type TPagesPersonalizationConfig = {
  full_width: boolean;
  font_size: TEditorFontSize;
  font_style: TEditorFontStyle;
  sticky_toolbar: boolean;
  /** "pages": the page on A4 sheets, like Google Docs; "pageless": one long page */
  page_layout: "pages" | "pageless";
  orientation: TEditorPageOrientation;
  /** the paper the pages are laid out on */
  page_size: TPageSize;
  /** each page's number in its margin, as in Google Docs; null for none */
  page_numbers: TEditorPageNumbers | null;
};

const DEFAULT_PERSONALIZATION_VALUES: TPagesPersonalizationConfig = {
  full_width: false,
  font_size: "large-font",
  font_style: "sans-serif",
  sticky_toolbar: true,
  page_layout: "pages",
  orientation: "portrait",
  page_size: DEFAULT_PAGE_SIZE,
  page_numbers: null,
};

export const usePageFilters = () => {
  // local storage
  const { storedValue: pagesConfig, setValue: setPagesConfig } = useLocalStorage<TPagesPersonalizationConfig>(
    "pages_config",
    DEFAULT_PERSONALIZATION_VALUES
  );
  // stored values
  const isFullWidth = useMemo(
    () => (pagesConfig?.full_width === undefined ? DEFAULT_PERSONALIZATION_VALUES.full_width : pagesConfig?.full_width),
    [pagesConfig?.full_width]
  );
  const isStickyToolbarEnabled = useMemo(
    () =>
      pagesConfig?.sticky_toolbar === undefined
        ? DEFAULT_PERSONALIZATION_VALUES.sticky_toolbar
        : pagesConfig?.sticky_toolbar,
    [pagesConfig?.sticky_toolbar]
  );
  const fontSize = useMemo(
    () => pagesConfig?.font_size ?? DEFAULT_PERSONALIZATION_VALUES.font_size,
    [pagesConfig?.font_size]
  );
  const fontStyle = useMemo(
    () => pagesConfig?.font_style ?? DEFAULT_PERSONALIZATION_VALUES.font_style,
    [pagesConfig?.font_style]
  );
  // update action
  const handleUpdateConfig = useCallback(
    (payload: Partial<TPagesPersonalizationConfig>) => {
      setPagesConfig({
        ...(pagesConfig ?? DEFAULT_PERSONALIZATION_VALUES),
        ...payload,
      });
    },
    [pagesConfig, setPagesConfig]
  );
  /**
   * @description action to update full_width value
   * @param {boolean} value
   */
  const handleFullWidth = useCallback(
    (value: boolean) => {
      handleUpdateConfig({
        full_width: value,
      });
    },
    [handleUpdateConfig]
  );
  /**
   * @description action to update font_size value
   * @param {TEditorFontSize} value
   */
  const handleFontSize = useCallback(
    (value: TEditorFontSize) => {
      handleUpdateConfig({
        font_size: value,
      });
    },
    [handleUpdateConfig]
  );
  /**
   * @description action to update font_size value
   * @param {TEditorFontSize} value
   */
  const handleFontStyle = useCallback(
    (value: TEditorFontStyle) => {
      handleUpdateConfig({
        font_style: value,
      });
    },
    [handleUpdateConfig]
  );
  /**
   * @description action to update full_width value
   * @param {boolean} value
   */
  const handleStickyToolbar = useCallback(
    (value: boolean) => {
      handleUpdateConfig({
        sticky_toolbar: value,
      });
    },
    [handleUpdateConfig]
  );

  const isPaged = (pagesConfig?.page_layout ?? DEFAULT_PERSONALIZATION_VALUES.page_layout) === "pages";
  const orientation = pagesConfig?.orientation ?? DEFAULT_PERSONALIZATION_VALUES.orientation;
  /** pages on A4 sheets, or one long page */
  const handlePaged = useCallback(
    (value: boolean) => handleUpdateConfig({ page_layout: value ? "pages" : "pageless" }),
    [handleUpdateConfig]
  );
  const pageSize = pagesConfig?.page_size ?? DEFAULT_PERSONALIZATION_VALUES.page_size;
  const handlePageSize = useCallback(
    (value: TPageSize) => handleUpdateConfig({ page_size: value }),
    [handleUpdateConfig]
  );
  const pageNumbers = pagesConfig?.page_numbers ?? DEFAULT_PERSONALIZATION_VALUES.page_numbers;
  const handlePageNumbers = useCallback(
    (value: TEditorPageNumbers | null) => handleUpdateConfig({ page_numbers: value }),
    [handleUpdateConfig]
  );
  const handleOrientation = useCallback(
    (value: TEditorPageOrientation) => handleUpdateConfig({ orientation: value }),
    [handleUpdateConfig]
  );

  return {
    isPaged,
    handlePaged,
    orientation,
    handleOrientation,
    pageSize,
    handlePageSize,
    pageNumbers,
    handlePageNumbers,
    fontSize,
    handleFontSize,
    fontStyle,
    handleFontStyle,
    isFullWidth,
    handleFullWidth,
    isStickyToolbarEnabled,
    handleStickyToolbar,
  };
};
