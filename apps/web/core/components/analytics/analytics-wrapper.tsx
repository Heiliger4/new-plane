import React from "react";
// plane package imports
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";

type Props = {
  i18nTitle: string;
  children: React.ReactNode;
  className?: string;
};

/** A tab of the analytics page: a quiet header, then its tiles and panels in one wide column. */
function AnalyticsWrapper(props: Props) {
  const { i18nTitle, children, className } = props;
  const { t } = useTranslation();
  return (
    <div className={cn("mx-auto w-full max-w-[1440px] px-4 py-6 md:px-6 md:py-8", className)}>
      <div className="mb-6 md:mb-8">
        <p className="text-11 font-semibold tracking-[0.18em] text-accent-primary uppercase">Analytics</p>
        <h1 className="mt-1 text-24 font-bold tracking-tight text-primary md:text-28">{t(i18nTitle)}</h1>
        <p className="mt-1 text-13 text-tertiary">Live numbers across the projects you can see.</p>
      </div>
      {children}
    </div>
  );
}

export default AnalyticsWrapper;
