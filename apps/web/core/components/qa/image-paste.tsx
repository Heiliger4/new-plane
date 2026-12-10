import { useEffect, useRef, useState } from "react";
import { ImagePlus, Loader2 } from "lucide-react";
// plane imports
import { EFileAssetType } from "@plane/types";
import { cn } from "@plane/utils";
// services
import { FileService } from "@/services/file.service";
// local imports
import { qaToastError } from "./helpers";

const fileService = new FileService();

export type TQaUploadedImage = { id: string; name: string; preview: string };

/**
 * Add images as evidence: paste one from the clipboard anywhere on the page (Ctrl+V), drop it, or choose a file.
 * Each is uploaded at once and handed back with a local preview.
 */
export function QaImagePaste(props: {
  workspaceSlug: string;
  projectId: string;
  onUploaded: (image: TQaUploadedImage) => void | Promise<void>;
  disabled?: boolean;
  maxMb?: number;
}) {
  const { workspaceSlug, projectId, onUploaded, disabled, maxMb = 10 } = props;
  const [uploading, setUploading] = useState(0);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const uploadOne = async (file: File) => {
    if (file.size > maxMb * 1024 * 1024) {
      qaToastError({ error: `${file.name || "The image"} is over ${maxMb} MB.` }, "Not added");
      return;
    }
    // a pasted image has no name: give it one
    const named = file.name ? file : new File([file], `screenshot-${Date.now()}.png`, { type: file.type });
    setUploading((n) => n + 1);
    try {
      const res = await fileService.uploadProjectAsset(
        workspaceSlug,
        projectId,
        { entity_identifier: "", entity_type: EFileAssetType.QA_EVIDENCE },
        named
      );
      await onUploaded({ id: res.asset_id, name: named.name, preview: URL.createObjectURL(named) });
    } catch (error) {
      qaToastError(error, "Image not uploaded");
    } finally {
      setUploading((n) => n - 1);
    }
  };

  const upload = async (files: File[]) => {
    await Promise.all(files.filter((file) => file.type.startsWith("image/")).map(uploadOne));
  };

  // a screenshot pasted anywhere on the page (Ctrl+V) is taken; pasted text goes where it always does
  const uploadRef = useRef(upload);
  uploadRef.current = upload;
  useEffect(() => {
    if (disabled) return;
    const onPaste = (event: ClipboardEvent) => {
      const files = Array.from(event.clipboardData?.files ?? []).filter((file) => file.type.startsWith("image/"));
      if (!files.length) return;
      event.preventDefault();
      void uploadRef.current(files);
    };
    document.addEventListener("paste", onPaste);
    return () => document.removeEventListener("paste", onPaste);
  }, [disabled]);

  return (
    <>
      <button
        type="button"
        disabled={disabled}
        aria-label="Paste, drop or choose an image"
        onDragOver={(event) => {
          if (disabled) return;
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setOver(false);
          if (!disabled) void upload(Array.from(event.dataTransfer.files));
        }}
        onClick={() => !disabled && input.current?.click()}
        className={cn(
          "flex w-full cursor-pointer items-center gap-2 rounded-md border border-dashed px-3 py-2.5 text-left text-12 text-secondary outline-none focus:border-accent-strong focus:bg-accent-primary/5",
          over ? "border-accent-strong bg-accent-primary/5" : "border-subtle hover:bg-layer-1",
          disabled && "cursor-not-allowed opacity-50"
        )}
      >
        {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ImagePlus className="h-4 w-4 text-tertiary" />}
        <span>{uploading ? "Uploading…" : "Paste a screenshot (Ctrl+V), drop an image, or choose a file"}</span>
      </button>
      <input
        ref={input}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(event) => {
          void upload(Array.from(event.target.files ?? []));
          event.target.value = "";
        }}
      />
    </>
  );
}
