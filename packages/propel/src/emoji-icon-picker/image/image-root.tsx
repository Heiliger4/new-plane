import { useRef, useState } from "react";
import { ImagePlus, Loader2 } from "lucide-react";
import { getFileURL } from "@plane/utils";
import { cn } from "../../utils/classname";

export type TImageAccept = {
  /** file extensions, e.g. [".ico"] */
  extensions: string[];
  /** how to name the allowed files in messages, e.g. "an .ico file" */
  label: string;
  /** largest file, in KB */
  maxSizeKB?: number;
};

const DEFAULT_ACCEPT: TImageAccept = {
  extensions: [".png", ".jpg", ".jpeg", ".webp", ".gif"],
  label: "a PNG, JPG, WebP or GIF image",
};

type Props = {
  onUpload: (file: File) => Promise<string>;
  onChange: (url: string) => void;
  currentImageUrl?: string;
  accept?: TImageAccept;
};

/** Upload a custom picture: drop it in or pick a file; square images look best. */
export function ImageRoot(props: Props) {
  const { onUpload, onChange, currentImageUrl, accept = DEFAULT_ACCEPT } = props;
  const maxSizeKB = accept.maxSizeKB ?? 5 * 1024;
  const sizeLabel = maxSizeKB >= 1024 ? `${Math.round(maxSizeKB / 1024)} MB` : `${maxSizeKB} KB`;
  const inputRef = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<string | undefined>(currentImageUrl ? getFileURL(currentImageUrl) : undefined);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    const name = file.name.toLowerCase();
    if (!accept.extensions.some((extension) => name.endsWith(extension))) return setError(`Use ${accept.label}.`);
    if (file.size > maxSizeKB * 1024) return setError(`The file can be up to ${sizeLabel}.`);
    setPreview(URL.createObjectURL(file));
    setIsUploading(true);
    try {
      const url = await onUpload(file);
      onChange(url);
    } catch {
      setError("The image couldn't be uploaded. Try again.");
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="flex h-full flex-col gap-3 p-3.5">
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setIsDragging(false);
          void handleFile(event.dataTransfer.files?.[0]);
        }}
        disabled={isUploading}
        className={cn(
          "relative flex flex-1 flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-subtle px-4 text-center transition-colors",
          isDragging ? "border-accent-strong bg-accent-subtle" : "hover:bg-layer-1"
        )}
      >
        {preview ? (
          <img src={preview} alt="" className="h-24 w-24 rounded-lg object-cover shadow-raised-100" />
        ) : (
          <span className="grid h-12 w-12 place-items-center rounded-full bg-layer-1">
            <ImagePlus className="h-5 w-5 text-tertiary" />
          </span>
        )}
        <span className="text-13 font-medium text-primary">
          {isUploading ? "Uploading…" : preview ? "Choose another image" : "Upload an image"}
        </span>
        <span className="text-11 text-tertiary">
          Drag {accept.label} here or click, up to {sizeLabel}.
        </span>
        {isUploading && (
          <span className="absolute inset-0 grid place-items-center rounded-lg bg-surface-1/60">
            <Loader2 className="h-5 w-5 animate-spin text-accent-primary" />
          </span>
        )}
      </button>
      {error && <p className="text-12 text-danger-primary">{error}</p>}
      <input
        ref={inputRef}
        type="file"
        accept={accept.extensions.join(",")}
        className="hidden"
        onChange={(event) => {
          void handleFile(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
    </div>
  );
}
