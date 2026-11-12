import { useCallback, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { useDropzone } from "react-dropzone";
import useSWR from "swr";
import { Download, FileText, Trash2 } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import { AlertModalCore } from "@plane/ui";
import { convertBytesToSize, getFileExtension, getFileURL, renderFormattedDate } from "@plane/utils";
// components
import { getFileIcon } from "@/components/icons";
import {
  PAGES_REMOVE_DOCUMENTS_PERMISSION,
  PAGES_UPLOAD_DOCUMENTS_PERMISSION,
  useFeaturePermissions,
} from "@/components/workspace-roles/use-feature-permissions";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";
import { useFileSize } from "@/hooks/use-file-size";
// services
import { ProjectPageDocumentService } from "@/services/page/project-page-document.service";
import type { TPageDocument } from "@/services/page/project-page-document.service";
// store
import type { TPageInstance } from "@/store/pages/base-page";

const documentService = new ProjectPageDocumentService();

const errorText = (err: unknown, fallback: string) => (err as { error?: string } | undefined)?.error ?? fallback;

type Props = {
  page: TPageInstance;
};

/**
 * Documents attached to the page (PDF, Word, Excel, ...), beside its content. Everyone who can open the page
 * downloads them; uploading and removing follow the role permissions "Upload documents to pages" and "Remove
 * documents from pages", on pages the person can edit. The server checks all of it too.
 */
export const PageNavigationPaneDocumentsTabPanel = observer(function PageNavigationPaneDocumentsTabPanel(props: Props) {
  const { page } = props;
  // navigation
  const { workspaceSlug, projectId: routeProjectId } = useParams();
  const slug = workspaceSlug?.toString();
  const projectId = routeProjectId?.toString() ?? page.project_ids?.[0];
  // store hooks
  const { data: currentUser } = useUser();
  const { getUserDetails } = useMember();
  const { hasPermission } = useFeaturePermissions(slug);
  const { maxFileSize } = useFileSize();
  // states
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [removing, setRemoving] = useState<{ document: TPageDocument | null; isSubmitting: boolean }>({
    document: null,
    isSubmitting: false,
  });
  // data
  const key = slug && projectId && page.id ? `PAGE_DOCUMENTS_${projectId}_${page.id}` : null;
  const { data: documents, isLoading, mutate } = useSWR(key, () => documentService.list(slug!, projectId!, page.id!));
  // derived values
  const canChange = !!page.isContentEditable;
  const canUpload = canChange && hasPermission(PAGES_UPLOAD_DOCUMENTS_PERMISSION);
  const canRemove = (document: TPageDocument) =>
    canChange &&
    (hasPermission(PAGES_REMOVE_DOCUMENTS_PERMISSION) ||
      (document.created_by === currentUser?.id && hasPermission(PAGES_UPLOAD_DOCUMENTS_PERMISSION)));

  const onDrop = useCallback(
    async (acceptedFiles: File[]) => {
      if (!slug || !projectId || !page.id) return;
      for (const file of acceptedFiles) {
        setUploadProgress(0);
        try {
          // one at a time, so the progress shown is the current file's
          // oxlint-disable-next-line no-await-in-loop
          await documentService.upload(slug, projectId, page.id, file, (event) => {
            if (event.total) setUploadProgress(Math.round((event.loaded / event.total) * 100));
          });
          setToast({ type: TOAST_TYPE.SUCCESS, title: "Uploaded", message: `${file.name} is attached to the page.` });
        } catch (err) {
          setToast({
            type: TOAST_TYPE.ERROR,
            title: "Not uploaded",
            message: errorText(err, `${file.name} could not be uploaded. Please try again.`),
          });
        }
      }
      setUploadProgress(null);
      void mutate();
    },
    [mutate, page.id, projectId, slug]
  );

  const { getRootProps, getInputProps, isDragActive, fileRejections } = useDropzone({
    onDrop: (files) => void onDrop(files),
    maxSize: maxFileSize,
    disabled: !canUpload || uploadProgress !== null,
  });

  const confirmRemove = async () => {
    const document = removing.document;
    if (!document || !slug || !projectId || !page.id) return;
    setRemoving({ document, isSubmitting: true });
    try {
      await documentService.remove(slug, projectId, page.id, document.id);
      await mutate((current) => current?.filter((item) => item.id !== document.id), { revalidate: false });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Removed", message: `${document.attributes.name} is removed.` });
      setRemoving({ document: null, isSubmitting: false });
    } catch (err) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not removed",
        message: errorText(err, "The document could not be removed. Please try again."),
      });
      setRemoving({ document, isSubmitting: false });
    }
  };

  if (!projectId)
    return <p className="px-4 pt-5 text-13 text-secondary">Documents can be attached to project pages.</p>;

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto px-4 pt-5 pb-4">
      {canUpload && (
        <div
          {...getRootProps()}
          className={`flex min-h-[64px] cursor-pointer flex-col items-center justify-center gap-1 rounded-md border-2 border-dashed px-3 py-2 text-center text-12 ${
            isDragActive ? "border-accent-strong bg-accent-primary/10" : "border-subtle bg-accent-primary/5"
          }`}
        >
          <input {...getInputProps()} />
          {uploadProgress !== null ? (
            <p className="text-accent-primary">Uploading... {uploadProgress}%</p>
          ) : isDragActive ? (
            <p className="text-accent-primary">Drop to upload</p>
          ) : (
            <>
              <p className="font-medium text-accent-primary">Click or drag documents here</p>
              <p className="text-11 text-tertiary">Up to {Math.round(maxFileSize / 1024 / 1024)} MB each</p>
            </>
          )}
          {fileRejections.length > 0 && uploadProgress === null && (
            <p className="text-11 text-danger-primary">
              Some files are too large (max {Math.round(maxFileSize / 1024 / 1024)} MB).
            </p>
          )}
        </div>
      )}

      {isLoading ? (
        <p className="text-13 text-secondary">Loading documents...</p>
      ) : !documents || documents.length === 0 ? (
        <div className="flex flex-col items-center gap-2 pt-8 text-center">
          <FileText className="size-8 text-tertiary" />
          <p className="text-14 font-medium">No documents yet</p>
          <p className="text-13 text-secondary">
            {canUpload
              ? "Attach PDFs, Word or Excel files and other documents to this page."
              : "Documents attached to this page will show here."}
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {documents.map((document) => {
            const uploader = getUserDetails(document.created_by)?.display_name;
            return (
              <li
                key={document.id}
                className="group/document flex items-center gap-2 rounded-sm border border-subtle px-2 py-2 transition-colors hover:bg-layer-1"
              >
                <span className="shrink-0">{getFileIcon(getFileExtension(document.attributes.name), 22)}</span>
                <div className="min-w-0 flex-1">
                  <Tooltip tooltipContent={document.attributes.name}>
                    <p className="truncate text-13 font-medium">{document.attributes.name}</p>
                  </Tooltip>
                  <p className="truncate text-11 text-secondary">
                    {convertBytesToSize(document.attributes.size)} · {renderFormattedDate(document.created_at)}
                    {uploader ? ` · ${uploader}` : ""}
                  </p>
                </div>
                <Tooltip tooltipContent="Download">
                  <a
                    href={getFileURL(document.asset_url)}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="grid size-6 shrink-0 place-items-center rounded-sm text-secondary hover:bg-layer-2 hover:text-primary"
                    aria-label={`Download ${document.attributes.name}`}
                  >
                    <Download className="size-3.5" />
                  </a>
                </Tooltip>
                {canRemove(document) && (
                  <Tooltip tooltipContent="Remove">
                    <button
                      type="button"
                      onClick={() => setRemoving({ document, isSubmitting: false })}
                      className="grid size-6 shrink-0 place-items-center rounded-sm text-secondary hover:bg-layer-2 hover:text-danger-primary"
                      aria-label={`Remove ${document.attributes.name}`}
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </Tooltip>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <AlertModalCore
        isOpen={!!removing.document}
        handleClose={() => !removing.isSubmitting && setRemoving({ document: null, isSubmitting: false })}
        handleSubmit={() => void confirmRemove()}
        isSubmitting={removing.isSubmitting}
        title="Remove document"
        content={
          <>
            Remove <span className="font-medium text-primary">{removing.document?.attributes.name}</span> from this
            page? People will no longer be able to download it.
          </>
        }
      />
    </div>
  );
});
