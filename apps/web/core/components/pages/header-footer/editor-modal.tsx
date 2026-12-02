import { useEffect, useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TPageHeaderFooter } from "@plane/types";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
// store
import type { TPageInstance } from "@/store/pages/base-page";
// local
import { FooterFields, HeaderFields } from "./fields";
import { EMPTY_HEADER_FOOTER, hasFooterContent, hasHeaderContent } from "./utils";

export type THeaderFooterPart = "header" | "footer";

type Props = {
  page: TPageInstance;
  /** which one was double-clicked; null when closed */
  part: THeaderFooterPart | null;
  onClose: () => void;
};

const HEADER_KEYS = ["left_image", "left_text", "right_image", "right_text", "divider"] as const;
const FOOTER_KEYS = ["footer_text", "page_numbers", "cover_pages", "hide_on_cover"] as const;

/**
 * The header or footer editor, opened by double-clicking a page's top or bottom margin. What is saved shows on every
 * page of the page (and of its PDF), for everyone.
 */
export const HeaderFooterEditorModal = observer(function HeaderFooterEditorModal(props: Props) {
  const { page, part, onClose } = props;
  const saved = page.view_props?.header_footer ?? null;
  const [draft, setDraft] = useState<TPageHeaderFooter>(saved ?? EMPTY_HEADER_FOOTER);
  const [isSaving, setIsSaving] = useState(false);

  // each time it opens, it starts from what the page has
  useEffect(() => {
    if (part) setDraft(page.view_props?.header_footer ?? EMPTY_HEADER_FOOTER);
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [part]);

  const save = async (next: TPageHeaderFooter) => {
    setIsSaving(true);
    try {
      // with nothing in the header or the footer, the page has none
      await page.updateHeaderFooter(hasHeaderContent(next) || hasFooterContent(next) ? next : null);
      onClose();
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: `The ${part} could not be saved.` });
    } finally {
      setIsSaving(false);
    }
  };

  /** the part being edited back to empty, the other part as it is */
  const removePart = () => {
    const keys = part === "header" ? HEADER_KEYS : FOOTER_KEYS;
    const cleared = Object.fromEntries(keys.map((key) => [key, EMPTY_HEADER_FOOTER[key]]));
    const base = saved ?? EMPTY_HEADER_FOOTER;
    void save({
      ...base,
      ...cleared,
      ...(part === "footer" ? { page_numbers: false } : { divider: false }),
    } as TPageHeaderFooter);
  };

  const exists = part === "header" ? !!saved && hasHeaderContent(saved) : !!saved && hasFooterContent(saved);

  return (
    <ModalCore isOpen={!!part} handleClose={onClose} position={EModalPosition.CENTER} width={EModalWidth.LG}>
      <div className="space-y-5 p-5">
        <h3 className="text-18 font-medium text-primary">{part === "header" ? "Header" : "Footer"}</h3>
        {part === "header" ? (
          <HeaderFields value={draft} onChange={(patch) => setDraft((current) => ({ ...current, ...patch }))} />
        ) : (
          <FooterFields value={draft} onChange={(patch) => setDraft((current) => ({ ...current, ...patch }))} />
        )}
      </div>
      <div className="flex items-center justify-between gap-2 border-t-[0.5px] border-subtle px-5 py-4">
        <div>
          {exists && (
            <Button variant="error-outline" size="lg" onClick={removePart} disabled={isSaving}>
              Remove {part}
            </Button>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="lg" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" size="lg" loading={isSaving} onClick={() => void save(draft)}>
            Save
          </Button>
        </div>
      </div>
    </ModalCore>
  );
});
