import { useState } from "react";
// plane imports
import type { TQaEvidence } from "@plane/types";
import { getFileURL } from "@plane/utils";
// local imports
import { QaImageViewer } from "./image-viewer";
import { QaVideoLinkRow } from "./video-preview";

/** Evidence as a list: images as thumbnails that open big, video links that open in a preview. */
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
        <QaVideoLinkRow
          key={item.id}
          url={item.url}
          label={item.caption}
          onRemove={onRemove ? () => onRemove(item.id) : undefined}
        />
      ))}
      <QaImageViewer
        images={images.map((i) => ({ src: getFileURL(i.image_url!) ?? "", name: i.caption }))}
        index={viewing}
        onChange={setViewing}
      />
    </div>
  );
}
