import { observer } from "mobx-react";
import { Gauge } from "lucide-react";
import { CustomSelect } from "@plane/ui";
import { cn } from "@plane/utils";
// local imports
import { useKPICatalog } from "./use-kpi-catalog";

type Props = {
  workspaceSlug: string;
  value: string | null | undefined;
  onChange: (templateKey: string) => void;
  disabled?: boolean;
  buttonClassName?: string;
};

/** Picks one of the registered KPI templates for a teamspace. */
export const KPITemplateSelect = observer(function KPITemplateSelect(props: Props) {
  const { workspaceSlug, value, onChange, disabled = false, buttonClassName } = props;
  const { catalog, getTemplate } = useKPICatalog(workspaceSlug);
  const selected = getTemplate(value);

  return (
    <CustomSelect
      value={value}
      label={
        <span className="flex items-center gap-1.5 truncate">
          <Gauge className="h-3.5 w-3.5 flex-shrink-0 text-tertiary" />
          <span className="truncate">{selected?.name ?? (catalog ? "Select a KPI template" : "Loading…")}</span>
        </span>
      }
      onChange={(key: string) => onChange(key)}
      disabled={disabled || !catalog}
      buttonClassName={cn("w-full rounded-md border border-subtle px-3 py-1.5 text-13", buttonClassName)}
      input
    >
      {catalog?.templates
        .filter((template) => template.is_configured)
        .map((template) => (
          <CustomSelect.Option key={template.key} value={template.key}>
            <div className="flex flex-col">
              <span className="text-13 text-primary">{template.name}</span>
              <span className="text-11 text-tertiary">{template.description}</span>
            </div>
          </CustomSelect.Option>
        ))}
    </CustomSelect>
  );
});
