// plane imports
import { cn } from "@plane/ui";
// components
import { BRAND, GOLD_TEXT, rgb } from "@/components/branding/eaglelion";

type Props = {
  className?: string;
  control?: React.ReactNode;
  description?: React.ReactNode;
  title?: React.ReactNode;
  variant?: "h3" | "h4" | "h6";
};

/**
 * The Eaglelion band behind a settings page's title: warm surface, maroon glow, a gold rule along the top and the
 * company's name above the title. Also used on its own by pages that lay out their own title row.
 */
export function SettingsBrandBand({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <div
      className={cn(
        "relative isolate z-10 w-full overflow-hidden rounded-2xl border border-subtle bg-layer-1 px-5 py-4 md:px-6",
        className
      )}
      style={{
        backgroundImage: `radial-gradient(ellipse 55% 160% at 100% 0%, ${rgb(BRAND.maroon, 0.2)}, transparent 70%), radial-gradient(ellipse 30% 100% at 0% 100%, ${rgb(BRAND.gold, 0.06)}, transparent 70%)`,
      }}
    >
      <span
        aria-hidden
        className="absolute inset-x-0 top-0 h-px"
        style={{
          background: `linear-gradient(to right, transparent, ${rgb(BRAND.gold, 0.7)}, ${rgb(BRAND.maroon, 0.8)}, transparent)`,
        }}
      />
      {children}
    </div>
  );
}

export function SettingsHeading({ className, control, description, title, variant = "h3" }: Props) {
  // sub-headings inside a page stay plain; the page title gets the brand band
  if (variant !== "h3")
    return (
      <div className={cn("flex flex-col items-start justify-between gap-4 md:flex-row md:items-center", className)}>
        <div className="flex flex-col items-start gap-1">
          {title && (
            <h3
              className={cn("text-primary", {
                "text-h4-medium": variant === "h4",
                "text-h6-medium": variant === "h6",
              })}
            >
              {title}
            </h3>
          )}
          {description && <p className="text-body-xs-regular text-tertiary">{description}</p>}
        </div>
        {control}
      </div>
    );

  return (
    <SettingsBrandBand className={className}>
      <div className="flex flex-col items-start justify-between gap-4 md:flex-row md:items-center">
        <div className="flex min-w-0 flex-col items-start gap-1">
          <p className={`text-11 font-semibold tracking-[0.3em] uppercase ${GOLD_TEXT}`}>Eaglelion System Group</p>
          {title && <h3 className="text-h3-medium text-primary">{title}</h3>}
          {description && <p className="text-body-xs-regular text-secondary">{description}</p>}
        </div>
        {control}
      </div>
    </SettingsBrandBand>
  );
}
