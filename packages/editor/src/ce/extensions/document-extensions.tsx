import { FileStack } from "lucide-react";
import type { HocuspocusProvider } from "@hocuspocus/provider";
import type { AnyExtension } from "@tiptap/core";
import { PageViewExtension, SlashCommands } from "@/extensions";
import type { TSlashCommandAdditionalOption } from "@/extensions";
// types
import type { IEditorProps, TExtensions, TUserDetails } from "@/types";

export type TDocumentEditorAdditionalExtensionsProps = Pick<
  IEditorProps,
  "disabledExtensions" | "flaggedExtensions" | "fileHandler" | "extendedEditorProps"
> & {
  isEditable: boolean;
  provider?: HocuspocusProvider;
  userDetails: TUserDetails;
};

export type TDocumentEditorAdditionalExtensionsRegistry = {
  isEnabled: (disabledExtensions: TExtensions[], flaggedExtensions: TExtensions[]) => boolean;
  getExtension: (props: TDocumentEditorAdditionalExtensionsProps) => AnyExtension;
};

/** "Page break" in a page's slash menu, after Divider: what follows starts on a new page when exported or printed */
const PAGE_BREAK_OPTION: TSlashCommandAdditionalOption = {
  commandKey: "page-break",
  key: "page-break",
  title: "Page break",
  description: "Start a new page when exported or printed.",
  searchTerms: ["page", "break", "new page", "pdf", "print", "split"],
  icon: <FileStack className="size-3.5" />,
  command: ({ editor, range }) => editor.chain().focus().deleteRange(range).setPageBreak().run(),
  section: "general",
  pushAfter: "divider",
};

const extensionRegistry: TDocumentEditorAdditionalExtensionsRegistry[] = [
  {
    // pages are drawn as A4 sheets, with a gap where each one is full
    isEnabled: () => true,
    getExtension: () => PageViewExtension,
  },
  {
    isEnabled: (disabledExtensions) => !disabledExtensions.includes("slash-commands"),
    getExtension: ({ disabledExtensions, flaggedExtensions }) =>
      SlashCommands({ disabledExtensions, flaggedExtensions, additionalOptions: [PAGE_BREAK_OPTION] }),
  },
];

export function DocumentEditorAdditionalExtensions(props: TDocumentEditorAdditionalExtensionsProps) {
  const { disabledExtensions, flaggedExtensions } = props;

  const documentExtensions = extensionRegistry
    .filter((config) => config.isEnabled(disabledExtensions, flaggedExtensions))
    .map((config) => config.getExtension(props));

  return documentExtensions;
}
