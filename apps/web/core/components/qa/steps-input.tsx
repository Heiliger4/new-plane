import { useRef } from "react";

const STEP = /^(\d+)\.\s?/;

/** Number the numbered lines 1, 2, 3 … in order; other lines stay as they are. */
export const renumberSteps = (text: string) => {
  let n = 0;
  return text
    .split("\n")
    .map((line) => (STEP.test(line) ? line.replace(STEP, `${++n}. `) : line))
    .join("\n");
};

type Props = {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  className?: string;
  rows?: number;
  placeholder?: string;
  ariaLabel?: string;
};

/**
 * Steps to reproduce as a numbered list, written as plain text ("1. Log in"), the way the workbook keeps them.
 * Starts at "1. ", Enter adds the next step, Enter on an empty step ends the list, Shift+Enter is a plain new line.
 */
export function QaStepsInput(props: Props) {
  const { id, value, onChange, className, rows = 4, placeholder, ariaLabel } = props;
  const ref = useRef<HTMLTextAreaElement>(null);

  const setWithCaret = (next: string, caret: number) => {
    onChange(next);
    requestAnimationFrame(() => ref.current?.setSelectionRange(caret, caret));
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    const area = event.currentTarget;
    const { selectionStart: start, selectionEnd: end } = area;
    const lineStart = value.lastIndexOf("\n", start - 1) + 1;
    const line = value.slice(lineStart, start);
    const match = line.match(STEP);
    if (!match) return;
    event.preventDefault();
    if (!line.slice(match[0].length).trim() && start === end) {
      // an empty step: end the list there
      const next = value.slice(0, lineStart) + value.slice(start);
      setWithCaret(next, lineStart);
      return;
    }
    const inserted = `\n${Number(match[1]) + 1}. `;
    const before = value.slice(0, start) + inserted;
    const next = renumberSteps(before + value.slice(end));
    // the renumbering keeps the length of the text before the caret unless a number gained a digit
    setWithCaret(next, renumberSteps(before).length);
  };

  return (
    <textarea
      ref={ref}
      id={id}
      aria-label={ariaLabel}
      className={className}
      rows={rows}
      value={value}
      placeholder={placeholder}
      onKeyDown={onKeyDown}
      onChange={(e) => onChange(e.target.value)}
      onFocus={() => {
        if (!value.trim()) setWithCaret("1. ", 3);
      }}
      onBlur={() => {
        if (/^\s*1\.\s*$/.test(value)) onChange("");
        else if (value !== renumberSteps(value)) onChange(renumberSteps(value));
      }}
    />
  );
}
