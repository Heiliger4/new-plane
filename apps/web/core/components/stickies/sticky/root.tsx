import { useCallback, useMemo, useState } from "react";
import { debounce } from "lodash-es";
import { observer } from "mobx-react";
import { Minimize2, Trash2 } from "lucide-react";
// plane types
import type { TSticky } from "@plane/types";
// plane utils
import { cn } from "@plane/utils";
// hooks
import { useSticky } from "@/hooks/use-stickies";
// components
import { STICKY_COLORS_LIST } from "../../editor/sticky-editor/color-palette";
import { StickyDeleteModal } from "../delete-modal";
import { StickyInput } from "./inputs";
import { getRandomStickyColor, useStickyOperations } from "./use-operations";

type TProps = {
  onClose?: () => void;
  workspaceSlug: string;
  className?: string;
  stickyId: string | undefined;
  showToolbar?: boolean;
  handleLayout?: () => void;
};
export const StickyNote = observer(function StickyNote(props: TProps) {
  const { onClose, workspaceSlug, className = "", stickyId, showToolbar, handleLayout } = props;
  // navigation
  // const pathName = usePathname();
  // states
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
  // store hooks
  const { stickies } = useSticky();
  // sticky operations
  const { stickyOperations } = useStickyOperations({ workspaceSlug });
  // derived values
  // a new sticky keeps the colour it was given, instead of a new random one on every render
  const [newStickyColor] = useState(getRandomStickyColor);
  const existingSticky = stickyId ? stickies[stickyId] : undefined;
  const stickyData: Partial<TSticky> = useMemo(
    () => (stickyId ? (existingSticky ?? {}) : { background_color: newStickyColor }),
    [stickyId, existingSticky, newStickyColor]
  );
  // const isStickiesPage = pathName?.includes("stickies");
  const backgroundColor =
    STICKY_COLORS_LIST.find((c) => c.key === stickyData?.background_color)?.backgroundColor ||
    STICKY_COLORS_LIST[0].backgroundColor;

  const handleChange = useCallback(
    async (payload: Partial<TSticky>) => {
      if (stickyId) {
        await stickyOperations.update(stickyId, payload);
      } else {
        await stickyOperations.create({
          ...stickyData,
          ...payload,
        });
      }
    },
    [stickyId, stickyOperations, stickyData]
  );

  // oxlint-disable-next-line react-hooks/exhaustive-deps -- a debounced function: its dependencies are listed below
  const debouncedFormSave = useCallback(
    debounce(async (payload: Partial<TSticky>) => {
      await handleChange(payload);
    }, 500),
    [stickyOperations, stickyData, handleChange]
  );

  const handleDelete = async () => {
    if (!stickyId) return;
    onClose?.();
    stickyOperations.remove(stickyId);
  };

  return (
    <>
      <StickyDeleteModal
        isOpen={isDeleteModalOpen}
        handleSubmit={handleDelete}
        handleClose={() => setIsDeleteModalOpen(false)}
      />
      <div
        className={cn("group/sticky relative flex h-fit w-full flex-col overflow-y-scroll rounded-sm", className)}
        style={{
          backgroundColor,
        }}
      >
        {/* {isStickiesPage && <StickyItemDragHandle isDragging={false} />}{" "} */}
        {stickyId && (
          <button
            type="button"
            aria-label="Delete sticky"
            title="Delete sticky"
            className={cn(
              "absolute top-2 z-[1] grid size-6 place-items-center rounded-sm text-primary/50 opacity-0 transition-opacity group-hover/sticky:opacity-100 hover:text-primary focus-visible:opacity-100",
              onClose ? "right-10" : "right-2"
            )}
            onClick={() => setIsDeleteModalOpen(true)}
          >
            <Trash2 className="size-4" />
          </button>
        )}
        {onClose && (
          <button type="button" className="flex flex-shrink-0 justify-end p-2.5" onClick={onClose}>
            <Minimize2 className="size-4" />
          </button>
        )}
        {/* inputs */}
        <div className="-mt-2">
          <StickyInput
            stickyData={stickyData}
            workspaceSlug={workspaceSlug}
            handleUpdate={(payload) => {
              handleLayout?.();
              debouncedFormSave(payload);
            }}
            stickyId={stickyId}
            handleDelete={() => setIsDeleteModalOpen(true)}
            handleChange={handleChange}
            showToolbar={showToolbar}
          />
        </div>
      </div>
    </>
  );
});
