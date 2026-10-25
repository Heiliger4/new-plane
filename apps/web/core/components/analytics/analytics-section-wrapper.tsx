import { cn } from "@plane/utils";

type Props = {
  title?: string;
  children: React.ReactNode;
  className?: string;
  subtitle?: string | null;
  actions?: React.ReactNode;
  headerClassName?: string;
};

/** One panel of the analytics page, with its title and actions on top. */
function AnalyticsSectionWrapper(props: Props) {
  const { title, children, className, actions, headerClassName } = props;
  return (
    <section className={cn("min-w-0 rounded-2xl border border-subtle bg-surface-1 p-5 md:p-6", className)}>
      <div className={cn("mb-5 flex flex-wrap items-center gap-3 text-nowrap", headerClassName)}>
        {title && (
          <h2 className="flex items-center gap-2.5 text-14 font-semibold text-primary">
            <span className="h-4 w-1 rounded-full bg-accent-primary" />
            {title}
          </h2>
        )}
        {actions}
      </div>
      {children}
    </section>
  );
}

export default AnalyticsSectionWrapper;
