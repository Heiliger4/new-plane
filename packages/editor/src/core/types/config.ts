// plane imports
import type { TExtendedFileHandler } from "@/plane-editor/types/config";

export type TFileHandler = {
  assetsUploadStatus: Record<string, number>; // blockId => progress percentage
  cancel: () => void;
  checkIfAssetExists: (assetId: string) => Promise<boolean>;
  delete: (assetSrc: string) => Promise<void>;
  getAssetDownloadSrc: (path: string) => Promise<string>;
  getAssetSrc: (path: string) => Promise<string>;
  restore: (assetSrc: string) => Promise<void>;
  upload: (blockId: string, file: File) => Promise<string>;
  duplicate: (assetId: string) => Promise<string>;
  validation: {
    /**
     * @description max file size in bytes
     * @example enter 5242880(5 * 1024 * 1024) for 5MB
     */
    maxFileSize: number;
  };
} & TExtendedFileHandler;

export type TEditorFontStyle = "sans-serif" | "serif" | "monospace";

export type TEditorFontSize = "small-font" | "large-font" | "mobile-font";

export type TEditorLineSpacing = "regular" | "small" | "mobile-regular";

export type TDisplayConfig = {
  fontStyle?: TEditorFontStyle;
  fontSize?: TEditorFontSize;
  lineSpacing?: TEditorLineSpacing;
  wideLayout?: boolean;
  /** pages drawn as sheets of paper, like a word processor, in this orientation; pageless when not set */
  pageLayout?: TEditorPageOrientation;
  /** the paper, upright, in CSS pixels (96 per inch); A4 (794 x 1123) when not set */
  pageSize?: { width: number; height: number };
  /** each page's number in its top or bottom margin, as in Google Docs; none when not set */
  pageNumbers?: TEditorPageNumbers;
};

export type TEditorPageNumbers = {
  position: "top" | "bottom";
  align: "left" | "center" | "right";
  /** the page numbering starts on, with 1 (the pages before it, such as a cover, show none); 1 when not set */
  startPage?: number;
};

export type TEditorPageOrientation = "portrait" | "landscape";

export type TUserDetails = {
  color: string;
  id: string;
  name: string;
  cookie?: string;
};

export type TRealtimeConfig = {
  url: string;
};

export type IMarking = {
  type: "heading";
  level: number;
  text: string;
  sequence: number;
};
