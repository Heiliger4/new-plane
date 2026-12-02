import { useEffect, useRef, useState } from "react";
import type { PageProps } from "@react-pdf/renderer";
import { pdf } from "@react-pdf/renderer";
import { Controller, useForm } from "react-hook-form";
import { useParams } from "react-router";
// plane editor
import type { EditorRefApi } from "@plane/editor";
// plane ui
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { CustomSelect, EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
// components
import { PDFDocument } from "@/components/editor/pdf";
import { withEditorPageBreaks } from "@/components/editor/pdf/document";
import { useProject } from "@/hooks/store/use-project";
import { useWorkspace } from "@/hooks/store/use-workspace";
import type { THeaderFooterSettings } from "./pdf-header-footer-fields";
import {
  PdfHeaderFooterFields,
  logoAsPng,
  readHeaderFooter,
  saveHeaderFooter,
  toPdfHeaderFooter,
} from "./pdf-header-footer-fields";
// hooks
import { useParseEditorContent } from "@/hooks/use-parse-editor-content";
import { usePageFilters } from "@/hooks/use-page-filters";

type Props = {
  editorRef: EditorRefApi | null;
  isOpen: boolean;
  onClose: () => void;
  pageTitle: string;
  /** the page's id, to remember its PDF header and footer for the next export */
  pageId?: string;
};

type TExportFormats = "pdf" | "markdown";
type TPageFormats = Exclude<PageProps["size"], undefined>;
type TContentVariety = "everything" | "no-assets";
type TPdfLayout = "custom" | "plain";

type TFormValues = {
  export_format: TExportFormats;
  page_format: TPageFormats;
  content_variety: TContentVariety;
};

const PDF_LAYOUTS: { key: TPdfLayout; label: string }[] = [
  { key: "custom", label: "Custom header & footer" },
  { key: "plain", label: "Plain page" },
];

const EXPORT_FORMATS: {
  key: TExportFormats;
  label: string;
}[] = [
  {
    key: "pdf",
    label: "PDF",
  },
  {
    key: "markdown",
    label: "Markdown",
  },
];

const PAGE_FORMATS: {
  key: TPageFormats;
  label: string;
}[] = [
  {
    key: "A4",
    label: "A4",
  },
  {
    key: "A3",
    label: "A3",
  },
  {
    key: "A2",
    label: "A2",
  },
  {
    key: "A5",
    label: "A5",
  },
  {
    key: "LETTER",
    label: "Letter",
  },
  {
    key: "LEGAL",
    label: "Legal",
  },
  {
    key: "TABLOID",
    label: "Tabloid",
  },
];

const CONTENT_VARIETY: {
  key: TContentVariety;
  label: string;
}[] = [
  {
    key: "everything",
    label: "Everything",
  },
  {
    key: "no-assets",
    label: "No images",
  },
];

const defaultValues: TFormValues = {
  export_format: "pdf",
  page_format: "A4",
  content_variety: "everything",
};

/**
 * Where the editor starts a new sheet on its own (the Pages layout draws a gap before the first block that no longer
 * fits): the indexes of those top-level blocks, and how many blocks there are. Null when the page isn't on sheets.
 */
const editorSheetStarts = (): { starts: number[]; blockCount: number } | null => {
  const sheet = document.querySelector(".frame-renderer.paged-layout");
  if (!sheet) return null;
  const roots = Array.from(sheet.querySelectorAll<HTMLElement>(".ProseMirror"));
  const root = roots.reduce<HTMLElement | null>(
    (largest, element) => (!largest || element.childElementCount > largest.childElementCount ? element : largest),
    null
  );
  if (!root) return null;
  const starts: number[] = [];
  let blockCount = 0;
  for (const child of Array.from(root.children)) {
    if (child.classList.contains("editor-page-gap")) starts.push(blockCount);
    else if (!child.classList.contains("editor-page-fill")) blockCount += 1;
  }
  return { starts, blockCount };
};

const initiateDownload = (blob: Blob, filename: string) => {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 1000);
};

// handle export as a PDF

export function ExportPageModal(props: Props) {
  const { editorRef, isOpen, onClose, pageTitle, pageId } = props;
  // states
  const [isExporting, setIsExporting] = useState(false);
  // params
  const { workspaceSlug, projectId } = useParams();
  // store hooks
  const { currentWorkspace } = useWorkspace();
  const { getProjectById } = useProject();
  const project = projectId ? getProjectById(projectId) : undefined;
  // the PDF is laid out like the page: on its paper (A4 unless the page setup chose another), portrait or landscape
  const { isPaged, orientation, pageSize, pageNumbers } = usePageFilters();
  const pageDefaults: TFormValues = { ...defaultValues, page_format: isPaged ? pageSize : defaultValues.page_format };
  // the header and footer last used for this page; the first time, the workspace and project logos and
  // "<project> User Guide", which the person can change or remove
  const [headerFooter, setHeaderFooter] = useState<THeaderFooterSettings | null>(null);
  // the workspace and project as they are when the dialog opens (the stores refresh them while it is open, and that
  // must not put the default logos back over the person's own)
  const brandRef = useRef({ project, currentWorkspace });
  brandRef.current = { project, currentWorkspace };
  useEffect(() => {
    if (!isOpen) {
      setHeaderFooter(null);
      return;
    }
    const remembered = readHeaderFooter(pageId);
    if (remembered) {
      setHeaderFooter(remembered);
      return;
    }
    let cancelled = false;
    const loadDefaults = async () => {
      const { project: openProject, currentWorkspace: workspace } = brandRef.current;
      const productName = openProject?.name ?? workspace?.name ?? "";
      const productLogo = openProject?.logo_props?.in_use === "image" ? openProject.logo_props.image?.url : null;
      const [left, right] = await Promise.all([logoAsPng(workspace?.logo_url), logoAsPng(productLogo)]);
      if (cancelled) return;
      // only if nothing was set meanwhile
      setHeaderFooter(
        (current) =>
          current ?? {
            enabled: true,
            left_image: left,
            left_text: left ? "" : (workspace?.name ?? ""),
            right_image: right,
            right_text: right ? "" : productName,
            divider: true,
            footer_text: productName ? `${productName} User Guide` : "",
            page_numbers: true,
            cover_pages: 0,
            hide_on_cover: false,
          }
      );
    };
    void loadDefaults();
    return () => {
      cancelled = true;
    };
  }, [isOpen, pageId]);
  /** a change to the header or footer, kept for this page right away (not only when exporting) */
  const updateHeaderFooter = (patch: Partial<THeaderFooterSettings>) =>
    setHeaderFooter((current) => {
      if (!current) return current;
      const next = { ...current, ...patch };
      saveHeaderFooter(pageId, next);
      return next;
    });
  // form info
  const { control, reset, watch } = useForm<TFormValues>({
    defaultValues: pageDefaults,
    values: pageDefaults,
    resetOptions: { keepDirtyValues: true },
  });
  // parse editor content
  const { replaceCustomComponentsFromHTMLContent, replaceCustomComponentsFromMarkdownContent, embedMarkdownImages } =
    useParseEditorContent({
      projectId,
      workspaceSlug: workspaceSlug ?? "",
    });
  // derived values
  const selectedExportFormat = watch("export_format");
  const selectedPageFormat = watch("page_format");
  const selectedContentVariety = watch("content_variety");
  const isPDFSelected = selectedExportFormat === "pdf";
  const fileName = pageTitle
    ?.toLowerCase()
    ?.replace(/[^a-z0-9-_]/g, "-")
    .replace(/-+/g, "-");
  // handle modal close
  const handleClose = () => {
    onClose();
    setTimeout(() => {
      reset(pageDefaults);
    }, 300);
  };

  const handleExportAsPDF = async () => {
    try {
      if (headerFooter) saveHeaderFooter(pageId, headerFooter);
      const layout = headerFooter ? toPdfHeaderFooter(headerFooter) : null;
      // the PDF's pages end where the editor's sheets do
      const sheets = isPaged ? editorSheetStarts() : null;
      const bodyHtml = editorRef?.getDocument().html ?? "<p></p>";
      const pagedHtml = sheets ? withEditorPageBreaks(bodyHtml, sheets.starts, sheets.blockCount) : bodyHtml;
      // with cover pages, the cover is the person's own: the page's title isn't printed above it
      const withTitle = !layout || layout.coverPages === 0;
      const pageContent = `${withTitle ? `<h1 class="page-title">${pageTitle}</h1>` : ""}${pagedHtml}`;
      const parsedPageContent = await replaceCustomComponentsFromHTMLContent({
        htmlContent: pageContent,
        noAssets: selectedContentVariety === "no-assets",
      });

      const blob = await pdf(
        <PDFDocument
          content={parsedPageContent}
          pageFormat={selectedPageFormat}
          orientation={isPaged ? orientation : "portrait"}
          pageNumbers={isPaged ? pageNumbers : null}
          headerFooter={layout}
        />
      ).toBlob();
      initiateDownload(blob, `${fileName}-${selectedPageFormat.toString().toLowerCase()}.pdf`);
    } catch (error) {
      throw new Error(`Error in exporting as a PDF: ${error}`, { cause: error });
    }
  };
  // handle export as markdown
  const handleExportAsMarkdown = async () => {
    try {
      const markdownContent = editorRef?.getMarkDown() ?? "";
      const parsedMarkdownContent = replaceCustomComponentsFromMarkdownContent({
        markdownContent,
        noAssets: selectedContentVariety === "no-assets",
      });

      // the images go inside the file, so they show wherever it's opened
      const withImages =
        selectedContentVariety === "no-assets"
          ? parsedMarkdownContent
          : await embedMarkdownImages(parsedMarkdownContent);
      const blob = new Blob([withImages], { type: "text/markdown" });
      initiateDownload(blob, `${fileName}.md`);
    } catch (error) {
      throw new Error(`Error in exporting as markdown: ${error}`, { cause: error });
    }
  };
  // handle export
  const handleExport = async () => {
    setIsExporting(true);
    try {
      if (selectedExportFormat === "pdf") {
        await handleExportAsPDF();
      }
      if (selectedExportFormat === "markdown") {
        await handleExportAsMarkdown();
      }
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Success!",
        message: "Page exported successfully.",
      });
      handleClose();
    } catch (error) {
      console.error("Error in exporting page:", error);
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Error!",
        message: "Page could not be exported. Please try again later.",
      });
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={handleClose} position={EModalPosition.CENTER} width={EModalWidth.SM}>
      <div>
        <div className="space-y-5 p-5">
          <h3 className="text-18 font-medium text-secondary">Export page</h3>
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h6 className="flex-shrink-0 text-13 text-secondary">Export format</h6>
              <Controller
                control={control}
                name="export_format"
                render={({ field: { onChange, value } }) => (
                  <CustomSelect
                    label={EXPORT_FORMATS.find((format) => format.key === value)?.label}
                    buttonClassName="border-none"
                    value={value}
                    onChange={(val: TExportFormats) => onChange(val)}
                    className="flex-shrink-0"
                    placement="bottom-end"
                  >
                    {EXPORT_FORMATS.map((format) => (
                      <CustomSelect.Option key={format.key} value={format.key}>
                        {format.label}
                      </CustomSelect.Option>
                    ))}
                  </CustomSelect>
                )}
              />
            </div>
            <div className="flex items-center justify-between gap-2">
              <h6 className="flex-shrink-0 text-13 text-secondary">Include content</h6>
              <Controller
                control={control}
                name="content_variety"
                render={({ field: { onChange, value } }) => (
                  <CustomSelect
                    label={CONTENT_VARIETY.find((variety) => variety.key === value)?.label}
                    buttonClassName="border-none"
                    value={value}
                    onChange={(val: TContentVariety) => onChange(val)}
                    className="flex-shrink-0"
                    placement="bottom-end"
                  >
                    {CONTENT_VARIETY.map((variety) => (
                      <CustomSelect.Option key={variety.key} value={variety.key}>
                        {variety.label}
                      </CustomSelect.Option>
                    ))}
                  </CustomSelect>
                )}
              />
            </div>
            {isPDFSelected && (
              <div className="flex items-center justify-between gap-2">
                <h6 className="flex-shrink-0 text-13 text-secondary">Page format</h6>
                <Controller
                  control={control}
                  name="page_format"
                  render={({ field: { onChange, value } }) => (
                    <CustomSelect
                      label={PAGE_FORMATS.find((format) => format.key === value)?.label}
                      buttonClassName="border-none"
                      value={value}
                      onChange={(val: TPageFormats) => onChange(val)}
                      className="flex-shrink-0"
                      placement="bottom-end"
                    >
                      {PAGE_FORMATS.map((format) => (
                        <CustomSelect.Option key={format.key.toString()} value={format.key}>
                          {format.label}
                        </CustomSelect.Option>
                      ))}
                    </CustomSelect>
                  )}
                />
              </div>
            )}
            {isPDFSelected && headerFooter && (
              <div className="flex items-center justify-between gap-2">
                <h6 className="flex-shrink-0 text-13 text-secondary">Layout</h6>
                <CustomSelect
                  label={
                    PDF_LAYOUTS.find((layout) => layout.key === (headerFooter.enabled ? "custom" : "plain"))?.label
                  }
                  buttonClassName="border-none"
                  value={headerFooter.enabled ? "custom" : "plain"}
                  onChange={(val: TPdfLayout) => updateHeaderFooter({ enabled: val === "custom" })}
                  className="flex-shrink-0"
                  placement="bottom-end"
                >
                  {PDF_LAYOUTS.map((layout) => (
                    <CustomSelect.Option key={layout.key} value={layout.key}>
                      {layout.label}
                    </CustomSelect.Option>
                  ))}
                </CustomSelect>
              </div>
            )}
            {isPDFSelected && headerFooter?.enabled && (
              <PdfHeaderFooterFields settings={headerFooter} onChange={updateHeaderFooter} />
            )}
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 border-t-[0.5px] border-subtle px-5 py-4">
          <Button variant="secondary" size="lg" onClick={handleClose}>
            Cancel
          </Button>
          <Button variant="primary" size="lg" loading={isExporting} onClick={handleExport}>
            {isExporting ? "Exporting" : "Export"}
          </Button>
        </div>
      </div>
    </ModalCore>
  );
}
