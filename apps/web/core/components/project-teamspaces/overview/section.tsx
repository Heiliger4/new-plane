import type { ReactNode } from "react";
import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@plane/utils";

type Props = { title: string; children: ReactNode; defaultOpen?: boolean };

/** Collapsible overview section ("Team's progress", "Relations", ...). */
export function TeamspaceOverviewSection(props: Props) {
  const { title, children, defaultOpen = true } = props;
  const [isOpen, setIsOpen] = useState(defaultOpen);

  return (
    <section className="border-b border-subtle py-5">
      <button
        type="button"
        onClick={() => setIsOpen((value) => !value)}
        className="flex items-center gap-1.5 text-14 font-medium text-primary"
        aria-expanded={isOpen}
      >
        {title}
        <ChevronDown className={cn("h-4 w-4 transition-transform", { "-rotate-90": !isOpen })} />
      </button>
      {isOpen && <div className="mt-4">{children}</div>}
    </section>
  );
}
