import { ExternalLink, Play, Trash2 } from "lucide-react";

/** A video link as a row: click it to open the video in a new tab, or remove it. */
export function QaVideoLinkRow(props: { url: string; label?: string; onRemove?: () => void; className?: string }) {
  const { url, label, onRemove, className } = props;
  return (
    <div
      className={
        className ?? "flex items-center gap-2 rounded-md border border-subtle px-3 py-2 text-12 hover:bg-layer-1"
      }
    >
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        className="flex min-w-0 flex-1 items-center gap-2"
        aria-label={`Open ${label || url} in a new tab`}
      >
        <Play className="h-3.5 w-3.5 flex-shrink-0 text-secondary" />
        <span className="min-w-0 flex-1 truncate text-accent-primary hover:underline">{label || url}</span>
        <ExternalLink className="h-3.5 w-3.5 flex-shrink-0 text-tertiary" />
      </a>
      {onRemove && (
        <button
          type="button"
          onClick={onRemove}
          aria-label="Remove link"
          className="text-tertiary hover:text-danger-primary"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
}
