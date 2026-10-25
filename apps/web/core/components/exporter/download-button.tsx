import { useState } from "react";
import { useParams } from "next/navigation";
import { Download } from "lucide-react";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { ProjectExportService } from "@/services/project/project-export.service";

const exportService = new ProjectExportService();

/** Asks for a short-lived link to the export and starts the download (the export stays private in storage) */
export function ExportDownloadButton({ exportId, className }: { exportId: string; className?: string }) {
  const { workspaceSlug } = useParams();
  const [isLoading, setIsLoading] = useState(false);

  const download = async () => {
    if (!workspaceSlug) return;
    setIsLoading(true);
    try {
      const { url } = await exportService.downloadLink(workspaceSlug.toString(), exportId);
      // the file is sent as an attachment, so the page stays where it is
      window.location.assign(url);
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Download failed",
        message: (error as { error?: string } | undefined)?.error ?? "The export couldn't be downloaded. Try again.",
      });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <button
      type="button"
      onClick={() => void download()}
      disabled={isLoading}
      className={className ?? "flex w-full items-center gap-1 font-medium text-accent-primary disabled:opacity-60"}
    >
      <Download className="h-4 w-4" />
      <span>{isLoading ? "Preparing…" : "Download"}</span>
    </button>
  );
}
