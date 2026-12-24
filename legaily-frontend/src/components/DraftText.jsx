import React, { useEffect } from "react";
import { EditorContent, useEditor, useEditorState } from "@tiptap/react";
import { Node, markInputRule, markPasteRule } from "@tiptap/core";
import { Slice } from "@tiptap/pm/model";
import Document from "@tiptap/extension-document";
import Paragraph from "@tiptap/extension-paragraph";
import Text from "@tiptap/extension-text";
import Bold, { starInputRegex, starPasteRegex } from "@tiptap/extension-bold";
import Underline from "@tiptap/extension-underline";
import HardBreak from "@tiptap/extension-hard-break";
import { Placeholder, UndoRedo } from "@tiptap/extensions";
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Bold as BoldIcon,
  Redo2,
  Underline as UnderlineIcon,
  Undo2,
} from "lucide-react";
import { docToMarkup, markupToDoc } from "../api/draftMarkup";
import "../styles/draftText.css";

const AlignedParagraph = Paragraph.extend({
  addAttributes() {
    return {
      align: {
        default: "left",
        parseHTML: (element) => {
          const align = element.style.textAlign || element.getAttribute("align");
          return ["center", "right"].includes(align) ? align : "left";
        },
        renderHTML: ({ align }) =>
          align === "left" ? {} : { style: `text-align: ${align}` },
      },
    };
  },
});

// Pushes the rest of the line to the right margin: "[NAME]      ... Petitioner".
const Gap = Node.create({
  name: "gap",
  group: "inline",
  inline: true,
  atom: true,
  selectable: false,
  addAttributes() {
    return {
      size: {
        default: 40,
        parseHTML: (element) => Number(element.dataset.gap) || 40,
        renderHTML: ({ size }) => ({ "data-gap": size }),
      },
    };
  },
  parseHTML: () => [{ tag: "span[data-gap]" }],
  renderHTML: ({ HTMLAttributes }) => ["span", HTMLAttributes],
});

// Tiptap also reads __text__ as bold; here it means underline.
const StarBold = Bold.extend({
  addInputRules() {
    return [markInputRule({ find: starInputRegex, type: this.type })];
  },
  addPasteRules() {
    return [markPasteRule({ find: starPasteRegex, type: this.type })];
  },
});

const extensions = [
  Document,
  AlignedParagraph,
  Text,
  StarBold,
  Underline,
  HardBreak,
  Gap,
  UndoRedo,
  Placeholder.configure({ placeholder: "Start typing your draft…" }),
];

/** The draft's text, shown with its real formatting. `value` is only read when
 *  the component mounts: give it a new `key` to show another draft. */
const DraftText = ({ value, onChange, disabled }) => {
  const editor = useEditor({
    extensions,
    content: markupToDoc(value),
    editorProps: {
      attributes: {
        role: "textbox",
        "aria-multiline": "true",
        "aria-label": "Draft text",
        class: "draft-text",
      },
      // Plain text keeps its blank lines, and text copied from an old draft
      // with ** and == gets its formatting.
      clipboardTextParser: (text, _context, _plain, view) =>
        Slice.maxOpen(view.state.schema.nodeFromJSON(markupToDoc(text)).content),
      clipboardTextSerializer: (slice) =>
        slice.content.textBetween(0, slice.content.size, "\n", (node) =>
          node.type.name === "gap" ? " ".repeat(node.attrs.size) : "\n"
        ),
    },
    onUpdate: ({ editor: current }) => onChange(docToMarkup(current.getJSON())),
  });

  useEffect(() => {
    editor?.setEditable(!disabled, false);
  }, [editor, disabled]);

  return (
    <div className="mt-4 flex min-h-[320px] flex-1 flex-col overflow-hidden rounded-[16px] border-2 border-ink-faint/25 bg-white focus-within:border-brand lg:min-h-0">
      {editor && <Toolbar editor={editor} disabled={disabled} />}
      <EditorContent
        editor={editor}
        className="flex min-h-0 flex-1 flex-col overflow-y-auto max-lg:max-h-[65vh]"
      />
    </div>
  );
};

const Toolbar = ({ editor, disabled }) => {
  const state = useEditorState({
    editor,
    selector: ({ editor: current }) => ({
      bold: current.isActive("bold"),
      underline: current.isActive("underline"),
      align: current.getAttributes("paragraph").align || "left",
      canUndo: current.can().undo(),
      canRedo: current.can().redo(),
    }),
  });
  const run = (change) => () => change(editor.chain().focus()).run();
  const align = (value) => run((chain) => chain.updateAttributes("paragraph", { align: value }));

  const buttons = [
    ["Bold (Ctrl+B)", BoldIcon, run((c) => c.toggleBold()), state.bold],
    ["Underline (Ctrl+U)", UnderlineIcon, run((c) => c.toggleUnderline()), state.underline],
    null,
    ["Align left", AlignLeft, align("left"), state.align === "left"],
    ["Centre", AlignCenter, align("center"), state.align === "center"],
    ["Align right", AlignRight, align("right"), state.align === "right"],
    null,
    ["Undo (Ctrl+Z)", Undo2, run((c) => c.undo()), undefined, !state.canUndo],
    ["Redo (Ctrl+Y)", Redo2, run((c) => c.redo()), undefined, !state.canRedo],
  ];

  return (
    <div
      role="toolbar"
      aria-label="Formatting"
      className="flex shrink-0 flex-wrap items-center gap-1 border-b border-ink-faint/25 px-3 py-2"
    >
      {buttons.map((button, index) => {
        if (!button) {
          return <span key={index} className="mx-1 h-5 w-px bg-ink-faint/30" />;
        }
        const [label, Icon, onClick, pressed, unavailable] = button;
        return (
          <button
            key={label}
            type="button"
            title={label}
            aria-label={label}
            aria-pressed={pressed}
            disabled={disabled || unavailable}
            onMouseDown={(e) => e.preventDefault()} // keep the selection
            onClick={onClick}
            className={`rounded-[8px] p-2 transition-colors disabled:opacity-30 ${
              pressed ? "bg-brand/10 text-brand" : "text-ink hover:bg-ink-faint/10"
            }`}
          >
            <Icon size={17} />
          </button>
        );
      })}
    </div>
  );
};

export default DraftText;
