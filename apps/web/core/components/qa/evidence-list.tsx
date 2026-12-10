import { useState } from "react";
import { ExternalLink, Play } from "lucide-react";
// plane imports
import type { TQaEvidence } from "@plane/types";
import { getFileURL } from "@plane/utils";
// local imports
import { QaImageViewer } from "./image-viewer";

/** Evidence as a list: images as thumbnails that open big, Jam recordings as links. */
export function QaEvidenceList(props: { evidence: TQaEvidence[]; onRemove?: (id: string) => void }) {
  const { evidence, onRemove } = props;
  const [viewing, setViewing] = useState<number | null>(null);
  const images = evidence.filter((e) => e.image_url);
  const links = evidence.filter((e) => !e.image_url);
  return (
    <div className="flex flex-col gap-2">
      {images.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {images.map((item, index) => (
            <div key={item.id} className="group relative h-16 w-24 overflow-hidden rounded-md border border-subtle">
              <button
                type="button"
                className="h-full w-full cursor-zoom-in"
                aria-label={`Open ${item.caption || "image"}`}
                onClick={() => setViewing(index)}
              >
                <img src={getFileURL(item.image_url!)} alt={item.caption} className="h-full w-full object-cover" />
              </button>
              {onRemove && (
                <button
                  type="button"
                  onClick={() => onRemove(item.id)}
                  className="absolute top-1 right-1 rounded-full bg-black/60 px-1.5 text-11 text-white opacity-0 group-hover:opacity-100"
                  aria-label="Remove image"
                >
                  ✕
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      {links.map((item) => (
        <div key={item.id} className="flex items-center gap-2 rounded-md border border-subtle px-3 py-2 text-12">
          <Play className="h-3.5 w-3.5 flex-shrink-0 text-secondary" />
          <a
            href={item.url}
            target="_blank"
            rel="noopener noreferrer"
            className="min-w-0 flex-1 truncate text-accent-primary hover:underline"
          >
            {item.caption || item.url}
          </a>
          <ExternalLink className="h-3 w-3 text-tertiary" />
          {onRemove && (
            <button
              type="button"
              onClick={() => onRemove(item.id)}
              className="text-tertiary hover:text-danger-primary"
              aria-label="Remove link"
            >
              ✕
            </button>
          )}
        </div>
      ))}
      <QaImageViewer
        images={images.map((i) => ({ src: getFileURL(i.image_url!) ?? "", name: i.caption }))}
        index={viewing}
        onChange={setViewing}
      />
    </div>
  );
}
