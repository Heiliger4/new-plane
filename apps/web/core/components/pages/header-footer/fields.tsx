import { useRef } from "react";
import { ImagePlus } from "lucide-react";
// plane imports
import { CloseIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TPageHeaderFooter } from "@plane/types";
import { Input, ToggleSwitch } from "@plane/ui";
// local
import {
  DEFAULT_IMAGE_SIZE,
  MAX_COVER_PAGES,
  MAX_IMAGE_BYTES,
  MAX_IMAGE_SIZE,
  MIN_IMAGE_SIZE,
  imageAsPng,
} from "./utils";

type TFieldsProps = {
  value: TPageHeaderFooter;
  /** merges the change into the latest value (an image arrives after it is read, other changes may come first) */
  onChange: (patch: Partial<TPageHeaderFooter>) => void;
};

/** One side of the header: an image (chosen from the computer) or, without one, a text. */
function HeaderSideField(props: {
  label: string;
  image: string | null;
  text: string;
  /** how high the image is drawn, in points */
  size: number;
  onImage: (image: string | null) => void;
  onText: (text: string) => void;
  onSize: (size: number) => void;
}) {
  const { label, image, text, size, onImage, onText, onSize } = props;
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
          <span className="group relative flex h-9 max-w-40 flex-shrink-0 items-center rounded-sm border-[0.5px] border-subtle bg-white px-1.5">
            <img src={image} alt={`${label} of the header`} className="h-6 max-w-36 object-contain" />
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
      {image && (
        <label className="flex items-center gap-2 text-12 text-tertiary">
          <span className="flex-shrink-0">Size</span>
          <input
            type="range"
            min={MIN_IMAGE_SIZE}
            max={MAX_IMAGE_SIZE}
            step={2}
            value={size}
            onChange={(e) => onSize(Number(e.target.value))}
            aria-label={`${label} image size`}
            className="w-full accent-[var(--txt-accent-primary)]"
          />
          <span className="w-9 flex-shrink-0 text-right tabular-nums">{size}pt</span>
        </label>
      )}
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

/**
 * The cover pages: how many pages at the start are a cover (the first page, by default), with no page number and,
 * unless switched on, no header or footer. In both editors, as it decides where either shows.
 */
function CoverFields(props: TFieldsProps) {
  const { value, onChange } = props;
  return (
    <div className="space-y-3 border-t-[0.5px] border-subtle pt-4">
      <div className="flex items-center justify-between gap-3">
        <label htmlFor="page-cover-pages" className="text-13 text-secondary">
          Cover pages
        </label>
        <Input
          id="page-cover-pages"
          type="number"
          min={0}
          max={MAX_COVER_PAGES}
          value={String(value.cover_pages)}
          onChange={(e) =>
            onChange({ cover_pages: Math.min(Math.max(0, Number(e.target.value) || 0), MAX_COVER_PAGES) })
          }
          className="w-16 text-13"
        />
      </div>
      {value.cover_pages > 0 && (
        <ToggleRow
          label="No header or footer on the cover pages"
          value={value.hide_on_cover}
          onChange={(hide_on_cover) => onChange({ hide_on_cover })}
        />
      )}
    </div>
  );
}

/** The header: an image or a text on each side, and a line under it. */
export function HeaderFields(props: TFieldsProps) {
  const { value, onChange } = props;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        <HeaderSideField
          label="Left"
          image={value.left_image}
          text={value.left_text}
          size={value.left_image_size ?? DEFAULT_IMAGE_SIZE}
          onImage={(image) => onChange({ left_image: image })}
          onText={(text) => onChange({ left_text: text })}
          onSize={(left_image_size) => onChange({ left_image_size })}
        />
        <HeaderSideField
          label="Right"
          image={value.right_image}
          text={value.right_text}
          size={value.right_image_size ?? DEFAULT_IMAGE_SIZE}
          onImage={(image) => onChange({ right_image: image })}
          onText={(text) => onChange({ right_text: text })}
          onSize={(right_image_size) => onChange({ right_image_size })}
        />
      </div>
      <ToggleRow label="Line under the header" value={value.divider} onChange={(divider) => onChange({ divider })} />
      <CoverFields value={value} onChange={onChange} />
    </div>
  );
}

/** The footer: a text, "Page X of Y" (the cover pages show no number), and the cover pages. */
export function FooterFields(props: TFieldsProps) {
  const { value, onChange } = props;
  return (
    <div className="space-y-4">
      <Input
        value={value.footer_text}
        onChange={(e) => onChange({ footer_text: e.target.value })}
        placeholder="Footer text, e.g. Ethio Direct User Guide"
        aria-label="Footer text"
        className="w-full text-13"
        maxLength={120}
      />
      <ToggleRow
        label={'Page numbers ("Page X of Y")'}
        value={value.page_numbers}
        onChange={(page_numbers) => onChange({ page_numbers })}
      />
      <CoverFields value={value} onChange={onChange} />
    </div>
  );
}
