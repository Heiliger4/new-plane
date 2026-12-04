// plane imports
import type { TPageHeaderFooter } from "@plane/types";
import { getFileURL } from "@plane/utils";
// local
import type { TPdfHeaderFooter } from "@/components/editor/pdf/document";

export const MAX_COVER_PAGES = 20;
/** how high a header image is drawn, in points on the page */
export const DEFAULT_IMAGE_SIZE = 28;
export const MIN_IMAGE_SIZE = 12;
export const MAX_IMAGE_SIZE = 72;
// header images are drawn up to 72pt high; 3× that keeps them sharp and small enough to keep on the page
const IMAGE_HEIGHT = 216;
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

export const EMPTY_HEADER_FOOTER: TPageHeaderFooter = {
  left_image: null,
  left_text: "",
  right_image: null,
  right_text: "",
  divider: true,
  footer_text: "",
  page_numbers: true,
  // the first page is a cover: no header, footer or page number there
  cover_pages: 1,
  hide_on_cover: true,
};

/** Whether the header has anything to show. */
export const hasHeaderContent = (value: TPageHeaderFooter) =>
  !!(value.left_image || value.left_text.trim() || value.right_image || value.right_text.trim());

/** Whether the footer has anything to show. */
export const hasFooterContent = (value: TPageHeaderFooter) => !!(value.footer_text.trim() || value.page_numbers);

/** The page's header and footer as the PDF takes them. */
export const toPdfHeaderFooter = (value: TPageHeaderFooter): TPdfHeaderFooter => ({
  leftImage: value.left_image,
  leftText: value.left_text,
  leftImageSize: value.left_image_size ?? DEFAULT_IMAGE_SIZE,
  rightImage: value.right_image,
  rightText: value.right_text,
  rightImageSize: value.right_image_size ?? DEFAULT_IMAGE_SIZE,
  divider: value.divider,
  footerText: value.footer_text,
  pageNumbers: value.page_numbers,
  coverPages: Math.min(Math.max(0, Math.floor(value.cover_pages || 0)), MAX_COVER_PAGES),
  hideOnCover: value.hide_on_cover,
});

/** An image (a file, or one of our logos) redrawn as a small PNG data: URL, which the PDF can draw whatever it was. */
export const imageAsPng = async (blob: Blob): Promise<string> => {
  const objectUrl = URL.createObjectURL(blob);
  try {
    const image = new window.Image();
    image.src = objectUrl;
    await image.decode();
    const height = Math.min(IMAGE_HEIGHT, image.naturalHeight || IMAGE_HEIGHT);
    const width = Math.max(1, Math.round((image.naturalWidth / Math.max(1, image.naturalHeight)) * height));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    canvas.getContext("2d")?.drawImage(image, 0, 0, width, height);
    return canvas.toDataURL("image/png");
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
};

/** One of our logos (workspace, project) as a PNG data: URL, or null when it can't be read. */
export const logoAsPng = async (src: string | null | undefined): Promise<string | null> => {
  const url = src ? getFileURL(src) : undefined;
  if (!url) return null;
  try {
    // our own logos come as their bytes from the API (the file store's redirect can't be read from here)
    const response = await fetch(url.includes("/api/assets/v2/static/") ? `${url}?content=1` : url, {
      credentials: "include",
    });
    return response.ok ? await imageAsPng(await response.blob()) : null;
  } catch {
    return null;
  }
};
