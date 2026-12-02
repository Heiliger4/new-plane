import { useEffect, useState } from "react";
import type { PageProps } from "@react-pdf/renderer";
import { pdf } from "@react-pdf/renderer";
import { Controller, useForm } from "react-hook-form";
import { useParams } from "react-router";
// plane editor
import type { EditorRefApi } from "@plane/editor";
// plane ui
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { CustomSelect, EModalPosition, EModalWidth, Input, ModalCore } from "@plane/ui";
import { getFileURL, renderFormattedDate } from "@plane/utils";
// components
import { PDFDocument } from "@/components/editor/pdf";
import type { TPdfGuide } from "@/components/editor/pdf/document";
import { useProject } from "@/hooks/store/use-project";
import { useWorkspace } from "@/hooks/store/use-workspace";
// hooks
import { useParseEditorContent } from "@/hooks/use-parse-editor-content";
import { usePageFilters } from "@/hooks/use-page-filters";

type Props = {
  editorRef: EditorRefApi | null;
  isOpen: boolean;
  onClose: () => void;
  pageTitle: string;
  /** the page's id, to remember its guide details (version, description) for the next export */
  pageId?: string;
  /** when the page was last changed, shown on the PDF's first page */
  updatedAt?: Date | string;
};

type TExportFormats = "pdf" | "markdown";
type TPageFormats = Exclude<PageProps["size"], undefined>;
type TContentVariety = "everything" | "no-assets";
type TPdfLayout = "guide" | "plain";

type TFormValues = {
  export_format: TExportFormats;
  page_format: TPageFormats;
  content_variety: TContentVariety;
  pdf_layout: TPdfLayout;
  product_name: string;
  description: string;
  version: string;
};

type TGuideDetails = Pick<TFormValues, "product_name" | "description" | "version">;

const PDF_LAYOUTS: { key: TPdfLayout; label: string }[] = [
  { key: "guide", label: "User guide" },
  { key: "plain", label: "Plain page" },
];

const guideStorageKey = (pageId: string) => `page-pdf-guide:${pageId}`;

/** The guide details last used for this page (kept in this browser), so the next export starts from them. */
const readGuideDetails = (pageId: string | undefined): Partial<TGuideDetails> => {
  if (!pageId) return {};
  try {
    const stored = window.localStorage.getItem(guideStorageKey(pageId));
    return stored ? (JSON.parse(stored) as Partial<TGuideDetails>) : {};
  } catch {
    return {};
  }
};

const saveGuideDetails = (pageId: string | undefined, details: TGuideDetails) => {
  if (!pageId) return;
  try {
    window.localStorage.setItem(guideStorageKey(pageId), JSON.stringify(details));
  } catch {
    // private mode or full storage: the details are just not remembered
  }
};

/**
 * A logo as a PNG data: URL the PDF can draw (it takes PNG or JPEG only; logos may be .ico, SVG or WebP), or null when
 * it can't be read, so the name shows instead.
 */
const logoAsPng = async (src: string | null | undefined): Promise<string | null> => {
  const url = src ? getFileURL(src) : undefined;
  if (!url) return null;
  try {
    // our own logos come as their bytes from the API (the file store's redirect can't be read from here)
    const response = await fetch(url.includes("/api/assets/v2/static/") ? `${url}?content=1` : url, {
      credentials: "include",
    });
    if (!response.ok) return null;
    const objectUrl = URL.createObjectURL(await response.blob());
    try {
      const image = new window.Image();
      image.src = objectUrl;
      await image.decode();
      const height = 112;
      const width = Math.max(1, Math.round((image.naturalWidth / Math.max(1, image.naturalHeight)) * height));
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      canvas.getContext("2d")?.drawImage(image, 0, 0, width, height);
      return canvas.toDataURL("image/png");
    } finally {
      URL.revokeObjectURL(objectUrl);
    }
  } catch {
    return null;
  }
};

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
  pdf_layout: "guide",
  product_name: "",
  description: "",
  version: "1.0",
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
  const { editorRef, isOpen, onClose, pageTitle, pageId, updatedAt } = props;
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
  const [rememberedGuide, setRememberedGuide] = useState<Partial<TGuideDetails>>({});
  useEffect(() => {
    if (isOpen) setRememberedGuide(readGuideDetails(pageId));
  }, [isOpen, pageId]);
  const pageDefaults: TFormValues = {
    ...defaultValues,
    page_format: isPaged ? pageSize : defaultValues.page_format,
    // the product is the project (or the workspace for a workspace page) unless named otherwise before
    product_name: project?.name ?? currentWorkspace?.name ?? "",
    ...rememberedGuide,
  };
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
  const isGuideLayout = watch("pdf_layout") === "guide";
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

  const buildGuide = async (): Promise<TPdfGuide | null> => {
    if (!isGuideLayout) return null;
    const details: TGuideDetails = {
      product_name: watch("product_name").trim(),
      description: watch("description").trim(),
      version: watch("version").trim(),
    };
    saveGuideDetails(pageId, details);
    const productLogoSrc = project?.logo_props?.in_use === "image" ? project.logo_props.image?.url : null;
    const [companyLogo, productLogo] = await Promise.all([
      logoAsPng(currentWorkspace?.logo_url),
      logoAsPng(productLogoSrc),
    ]);
    const productName = details.product_name || project?.name || currentWorkspace?.name || pageTitle;
    return {
      title: pageTitle,
      description: details.description,
      version: details.version,
      updatedAt: updatedAt ? renderFormattedDate(updatedAt) : undefined,
      companyName: currentWorkspace?.name ?? "",
      companyLogo,
      productName,
      productLogo,
    };
  };

  const handleExportAsPDF = async () => {
    try {
      const guide = await buildGuide();
      // the guide layout shows the title in its own block on page 1
      const pageContent = `${guide ? "" : `<h1 class="page-title">${pageTitle}</h1>`}${editorRef?.getDocument().html ?? "<p></p>"}`;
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
          guide={guide}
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
            {isPDFSelected && (
              <div className="flex items-center justify-between gap-2">
                <h6 className="flex-shrink-0 text-13 text-secondary">Layout</h6>
                <Controller
                  control={control}
                  name="pdf_layout"
                  render={({ field: { onChange, value } }) => (
                    <CustomSelect
                      label={PDF_LAYOUTS.find((layout) => layout.key === value)?.label}
                      buttonClassName="border-none"
                      value={value}
                      onChange={(val: TPdfLayout) => onChange(val)}
                      className="flex-shrink-0"
                      placement="bottom-end"
                    >
                      {PDF_LAYOUTS.map((layout) => (
                        <CustomSelect.Option key={layout.key} value={layout.key}>
                          {layout.label}
                        </CustomSelect.Option>
                      ))}
                    </CustomSelect>
                  )}
                />
              </div>
            )}
            {isPDFSelected && isGuideLayout && (
              <div className="space-y-2 rounded-md border-[0.5px] border-subtle p-3">
                <p className="text-11 text-tertiary">
                  The workspace logo shows top-left and the project logo top-right of every page, with &quot;
                  {watch("product_name") || "Product"} User Guide&quot; and &quot;Page X of Y&quot; at the bottom.
                </p>
                {(
                  [
                    { name: "product_name", label: "Product or service", placeholder: "e.g. Ethio Direct" },
                    { name: "description", label: "Short description", placeholder: "What this guide covers" },
                    { name: "version", label: "Version", placeholder: "e.g. 1.0" },
                  ] as const
                ).map((field) => (
                  <div key={field.name} className="flex items-center justify-between gap-3">
                    <label htmlFor={`pdf-${field.name}`} className="flex-shrink-0 text-13 text-secondary">
                      {field.label}
                    </label>
                    <Controller
                      control={control}
                      name={field.name}
                      render={({ field: { onChange, value } }) => (
                        <Input
                          id={`pdf-${field.name}`}
                          value={value}
                          onChange={(e) => onChange(e.target.value)}
                          placeholder={field.placeholder}
                          className="w-52 text-13"
                          maxLength={field.name === "description" ? 300 : 80}
                        />
                      )}
                    />
                  </div>
                ))}
              </div>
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
