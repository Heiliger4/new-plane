import { useEffect } from "react";
import { createPortal } from "react-dom";
import { ChevronLeft, ChevronRight, Download, X } from "lucide-react";

export type TQaViewerImage = { src: string; name?: string };

/**
 * An image shown big over the page: ← → move between the images, Esc or a click outside closes it.
 */
export function QaImageViewer(props: {
  images: TQaViewerImage[];
  index: number | null;
  onChange: (index: number | null) => void;
}) {
  const { images, index, onChange } = props;
  const open = index !== null && !!images[index];
  const count = images.length;

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onChange(null);
      else if (event.key === "ArrowRight" && count > 1) onChange(((index ?? 0) + 1) % count);
      else if (event.key === "ArrowLeft" && count > 1) onChange(((index ?? 0) - 1 + count) % count);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, index, count, onChange]);

  if (!open) return null;
  const image = images[index];
  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label={image.name || "Image"}
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/85 p-6"
      onClick={() => onChange(null)}
      onKeyDown={(event) => event.key === "Escape" && onChange(null)}
    >
      <div className="absolute top-4 right-4 flex gap-2">
        <a
          href={image.src}
          target="_blank"
          rel="noopener noreferrer"
          download={image.name}
          onClick={(event) => event.stopPropagation()}
          className="grid h-9 w-9 place-items-center rounded-full bg-white/10 text-white hover:bg-white/20"
          aria-label="Open the original"
          title="Open the original"
        >
          <Download className="h-4 w-4" />
        </a>
        <button
          type="button"
          onClick={() => onChange(null)}
          className="grid h-9 w-9 place-items-center rounded-full bg-white/10 text-white hover:bg-white/20"
          aria-label="Close"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      {count > 1 && (
        <>
          <button
            type="button"
            onClick={(event) => {
              event.stopPropagation();
              onChange((index - 1 + count) % count);
            }}
            className="absolute left-4 grid h-10 w-10 place-items-center rounded-full bg-white/10 text-white hover:bg-white/20"
            aria-label="Previous image"
          >
            <ChevronLeft className="h-5 w-5" />
          </button>
          <button
            type="button"
            onClick={(event) => {
              event.stopPropagation();
              onChange((index + 1) % count);
            }}
            className="absolute right-4 grid h-10 w-10 place-items-center rounded-full bg-white/10 text-white hover:bg-white/20"
            aria-label="Next image"
          >
            <ChevronRight className="h-5 w-5" />
          </button>
        </>
      )}
      <figure
        className="flex max-h-full max-w-full flex-col items-center gap-2"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.stopPropagation()}
      >
        <img src={image.src} alt={image.name ?? ""} className="max-h-[85vh] max-w-[90vw] rounded-md object-contain" />
        <figcaption className="text-12 text-white/70">
          {image.name}
          {count > 1 && ` · ${index + 1} of ${count}`}
        </figcaption>
      </figure>
    </div>,
    document.body
  );
}
