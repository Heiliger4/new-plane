import { useState } from "react";
import { observer } from "mobx-react";
import { X } from "lucide-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { EmojiPicker, EmojiIconPickerTypes, Logo } from "@plane/propel/emoji-icon-picker";
import { cn } from "@plane/utils";
// store
import type { TPageInstance } from "@/store/pages/base-page";

type Props = {
  className?: string;
  page: TPageInstance;
};

export const PageEditorHeaderLogoPicker = observer(function PageEditorHeaderLogoPicker(props: Props) {
  const { className, page } = props;
  // states
  const [isLogoPickerOpen, setIsLogoPickerOpen] = useState(false);
  // derived values
  const { t } = useTranslation();
  const { logo_props, isContentEditable, updatePageLogo, removePageLogo } = page;
  const isLogoSelected = !!logo_props?.in_use;

  return (
    <div
      className={cn(className, "group/page-logo pointer-events-none max-h-0 transition-all duration-300 ease-linear", {
        "pointer-events-auto max-h-[56px]": isLogoSelected,
      })}
    >
      <EmojiPicker
        isOpen={isLogoPickerOpen}
        handleToggle={(val) => setIsLogoPickerOpen(val)}
        className="flex items-center justify-center"
        buttonClassName="flex items-center justify-center"
        label={
          <div
            className={cn("-ml-[8px] grid size-[56px] place-items-center rounded-sm transition-colors", {
              "hover:bg-layer-1": isContentEditable,
            })}
          >
            {isLogoSelected && <Logo logo={logo_props} size={48} type="lucide" />}
          </div>
        }
        onChange={updatePageLogo}
        defaultIconColor={logo_props?.in_use && logo_props.in_use === "icon" ? logo_props?.icon?.color : undefined}
        defaultOpen={
          logo_props?.in_use && logo_props?.in_use === "emoji" ? EmojiIconPickerTypes.EMOJI : EmojiIconPickerTypes.ICON
        }
        disabled={!isContentEditable}
      />
      {isLogoSelected && isContentEditable && (
        <button
          type="button"
          onClick={() => void removePageLogo()}
          className="ml-1 flex items-center gap-1 self-center rounded-sm p-1 text-13 font-medium text-tertiary opacity-0 transition-opacity outline-none group-hover/page-logo:opacity-100 hover:bg-layer-1 focus-visible:opacity-100"
          aria-label={t("common.remove")}
        >
          <X className="size-3.5 flex-shrink-0" />
          {t("common.remove")}
        </button>
      )}
    </div>
  );
});
