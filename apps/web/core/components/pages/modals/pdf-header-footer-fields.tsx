import { useRef } from "react";
import { ImagePlus } from "lucide-react";
// plane imports
import { CloseIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Input, ToggleSwitch } from "@plane/ui";
import { getFileURL } from "@plane/utils";
// local
import type { TPdfHeaderFooter } from "@/components/editor/pdf/document";

/** The header and footer someone sets up for a page's PDF, as kept in their browser per page. */
export type THeaderFooterSettings = {
  /** false: a plain page, as before (the page setup's page numbers) */
  enabled: boolean;
  left_image: string | null;
  left_text: string;
  right_image: string | null;
  right_text: string;
  divider: boolean;
  footer_text: string;
  page_numbers: boolean;
  /** how many pages at the start (a cover, a contents page) get no page number */
  cover_pages: number;
  /** the cover pages also go without the header and footer */
  hide_on_cover: boolean;
};

const MAX_COVER_PAGES = 20;
// header images are drawn 28pt high; 4× that keeps them sharp, and small enough to keep in the browser
const IMAGE_HEIGHT = 112;
const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

const storageKey = (pageId: string) => `page-pdf-header-footer:${pageId}`;

export const readHeaderFooter = (pageId: string | undefined): THeaderFooterSettings | null => {
  if (!pageId) return null;
  try {
    const stored = window.localStorage.getItem(storageKey(pageId));
    return stored ? (JSON.parse(stored) as THeaderFooterSettings) : null;
  } catch {
    return null;
  }
};

export const saveHeaderFooter = (pageId: string | undefined, settings: THeaderFooterSettings) => {
  if (!pageId) return;
  try {
    window.localStorage.setItem(storageKey(pageId), JSON.stringify(settings));
  } catch {
    // private mode or full storage: the settings are just not remembered
  }
};

/** The settings as the PDF takes them. */
export const toPdfHeaderFooter = (settings: THeaderFooterSettings): TPdfHeaderFooter | null =>
  settings.enabled
    ? {
        leftImage: settings.left_image,
        leftText: settings.left_text,
        rightImage: settings.right_image,
        rightText: settings.right_text,
        divider: settings.divider,
        footerText: settings.footer_text,
        pageNumbers: settings.page_numbers,
        coverPages: Math.min(Math.max(0, Math.floor(settings.cover_pages || 0)), MAX_COVER_PAGES),
        hideOnCover: settings.hide_on_cover,
      }
    : null;

/** An image (a file, or one of our logos) redrawn as a small PNG data: URL, which the PDF can draw whatever it was. */
const imageAsPng = async (blob: Blob): Promise<string> => {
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

/** One side of the header: an image (chosen from the computer) or, without one, a text. */
function HeaderSideField(props: {
  label: string;
  image: string | null;
  text: string;
  onImage: (image: string | null) => void;
  onText: (text: string) => void;
}) {
  const { label, image, text, onImage, onText } = props;
  const inputRef = useRef<HTMLInputElement>(null);

  const pick = async (file: File | undefined) => {
    if (!file) return;
    if (!file.type.startsWith("image/") || file.size > MAX_IMAGE_BYTES) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Image not added", message: "Choose an image of up to 5 MB." });
      return;
    }
    try {
      onImage(await imageAsPng(file));
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Image not added", message: "This image could not be read." });
    }
  };

  return (
    <div className="space-y-1.5">
      <p className="text-12 font-medium text-secondary">{label}</p>
      <div className="flex items-center gap-2">
        {image ? (
          <span className="group relative flex h-9 max-w-36 flex-shrink-0 items-center rounded-sm border-[0.5px] border-subtle bg-white px-1.5">
            <img src={image} alt={`${label} of the header`} className="h-6 max-w-32 object-contain" />
            <button
              type="button"
              aria-label={`Remove the ${label.toLowerCase()} image`}
              className="absolute -top-1.5 -right-1.5 hidden rounded-full border-[0.5px] border-subtle bg-surface-1 p-0.5 group-hover:block"
              onClick={() => onImage(null)}
            >
              <CloseIcon className="size-2.5" />
            </button>
          </span>
        ) : (
          <Input
            value={text}
            onChange={(e) => onText(e.target.value)}
            placeholder="Text (or add an image)"
            aria-label={`${label} text`}
            className="w-full min-w-0 text-13"
            maxLength={80}
          />
        )}
        <button
          type="button"
          className="flex flex-shrink-0 items-center gap-1 rounded-sm border-[0.5px] border-subtle px-2 py-1.5 text-12 text-secondary hover:bg-layer-1"
          onClick={() => inputRef.current?.click()}
        >
          <ImagePlus className="size-3.5" />
          {image ? "Replace" : "Image"}
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="image/*"
          className="hidden"
          onChange={(e) => {
            void pick(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </div>
    </div>
  );
}

function ToggleRow(props: { label: string; value: boolean; onChange: (value: boolean) => void }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-13 text-secondary">{props.label}</span>
      <ToggleSwitch value={props.value} onChange={props.onChange} label={props.label} size="sm" />
    </div>
  );
}

/** The header, footer and cover pages of a page's PDF. */
export function PdfHeaderFooterFields(props: {
  settings: THeaderFooterSettings;
  /** merges the change into the latest settings (an image arrives after it is read, other changes may come first) */
  onChange: (patch: Partial<THeaderFooterSettings>) => void;
}) {
  const { settings, onChange } = props;
  const set = onChange;

  return (
    <div className="space-y-4 rounded-md border-[0.5px] border-subtle p-3">
      <div className="space-y-3">
        <p className="text-13 font-medium text-primary">Header</p>
        <div className="grid grid-cols-2 gap-3">
          <HeaderSideField
            label="Left"
            image={settings.left_image}
            text={settings.left_text}
            onImage={(image) => set({ left_image: image })}
            onText={(text) => set({ left_text: text })}
          />
          <HeaderSideField
            label="Right"
            image={settings.right_image}
            text={settings.right_text}
            onImage={(image) => set({ right_image: image })}
            onText={(text) => set({ right_text: text })}
          />
        </div>
        <ToggleRow label="Line under the header" value={settings.divider} onChange={(divider) => set({ divider })} />
      </div>
      <div className="space-y-3 border-t-[0.5px] border-subtle pt-3">
        <p className="text-13 font-medium text-primary">Footer</p>
        <Input
          value={settings.footer_text}
          onChange={(e) => set({ footer_text: e.target.value })}
          placeholder="Footer text, e.g. Ethio Direct User Guide"
          aria-label="Footer text"
          className="w-full text-13"
          maxLength={120}
        />
        <ToggleRow
          label={'Page numbers ("Page X of Y")'}
          value={settings.page_numbers}
          onChange={(page_numbers) => set({ page_numbers })}
        />
      </div>
      <div className="space-y-3 border-t-[0.5px] border-subtle pt-3">
        <div className="flex items-center justify-between gap-3">
          <label htmlFor="pdf-cover-pages" className="text-13 text-secondary">
            Cover pages without a page number
          </label>
          <Input
            id="pdf-cover-pages"
            type="number"
            min={0}
            max={MAX_COVER_PAGES}
            value={String(settings.cover_pages)}
            onChange={(e) => {
              const coverPages = Math.min(Math.max(0, Number(e.target.value) || 0), MAX_COVER_PAGES);
              // a cover is usually a blank page with its title: no header or footer, unless switched back on
              set({
                cover_pages: coverPages,
                ...(settings.cover_pages === 0 && coverPages > 0 ? { hide_on_cover: true } : {}),
              });
            }}
            className="w-16 text-13"
          />
        </div>
        {settings.cover_pages > 0 && (
          <ToggleRow
            label="No header or footer on the cover pages"
            value={settings.hide_on_cover}
            onChange={(hide_on_cover) => set({ hide_on_cover })}
          />
        )}
      </div>
    </div>
  );
}
