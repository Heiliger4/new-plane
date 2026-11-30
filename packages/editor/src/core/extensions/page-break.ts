import { mergeAttributes, Node } from "@tiptap/core";
import { TextSelection } from "@tiptap/pm/state";
// constants
import { CORE_EXTENSIONS } from "@/constants/extension";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    [CORE_EXTENSIONS.PAGE_BREAK]: {
      /** End the page here: what follows starts on a new page when the page is exported or printed */
      setPageBreak: () => ReturnType;
    };
  }
}

/**
 * A page break in a page: everything after it starts on a new page in a PDF export and when printed. In the editor it
 * shows as a dashed line naming the page that starts after it ("Page 2"), counted with CSS so it stays right as
 * breaks are added, moved or removed.
 */
export const PageBreakExtension = Node.create({
  name: CORE_EXTENSIONS.PAGE_BREAK,
  group: "block",
  atom: true,
  selectable: true,
  draggable: true,

  addStorage() {
    return {
      // Markdown exports keep it as the page break Markdown tools understand (Typora, Pandoc, Markdown to PDF)
      markdown: {
        serialize(state: { write: (text: string) => void; closeBlock: (node: unknown) => void }, node: unknown) {
          state.write('<div style="page-break-after: always;"></div>');
          state.closeBlock(node);
        },
      },
    };
  },

  parseHTML() {
    return [{ tag: `div[data-type="${this.name}"]` }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["div", mergeAttributes(HTMLAttributes, { "data-type": this.name, class: "editor-page-break" })];
  },

  addCommands() {
    return {
      setPageBreak:
        () =>
        ({ chain }) =>
          chain()
            .insertContent({ type: this.name })
            .command(({ tr, dispatch }) => {
              if (!dispatch) return true;
              // keep typing on the new page: after the break, in the next text block or a new paragraph
              const { $to } = tr.selection;
              const after = $to.nodeAfter;
              if (after?.isTextblock) {
                tr.setSelection(TextSelection.create(tr.doc, $to.pos + 1));
              } else {
                const paragraph = tr.doc.type.schema.nodes.paragraph?.create();
                if (paragraph) {
                  tr.insert($to.pos, paragraph);
                  tr.setSelection(TextSelection.create(tr.doc, $to.pos + 1));
                }
              }
              tr.scrollIntoView();
              return true;
            })
            .run(),
    };
  },
});
