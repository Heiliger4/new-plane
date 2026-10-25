import Link from "next/link";
import { EaglelionMark } from "@plane/propel/icons";

export function AuthHeader() {
  return (
    <div className="sticky top-0 flex w-full flex-shrink-0 items-center justify-between gap-6">
      <Link href="/">
        <span className="inline-flex items-center gap-2.5" aria-label="Eaglelion">
          <EaglelionMark height={28} />
          <span aria-hidden className="text-11 font-semibold tracking-[0.3em] text-primary uppercase">
            Eaglelion
          </span>
        </span>
      </Link>
    </div>
  );
}
