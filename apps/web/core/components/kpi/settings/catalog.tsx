import { Fragment, useState } from "react";
import { observer } from "mobx-react";
import { CalendarDays, ChevronDown, ChevronRight, GitBranch, Lock, Plus, Trash2, Zap } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { IKPICatalog, IKPITemplate, IKPITemplateVersion } from "@plane/types";
import { cn, renderFormattedDate } from "@plane/utils";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";
// local imports
import { TableHead, VersionStatusBadge, WeightChips, notifyError, notifySuccess } from "./common";
import { CreateKPITemplateModal } from "./create-template-modal";

type Props = {
  workspaceSlug: string;
  catalog: IKPICatalog;
  onOpenVersion: (templateKey: string, versionId: string) => void;
  onRefresh: () => Promise<unknown>;
};

const COLUMNS = [
  { label: "KPI framework & version history", className: "w-[34%]" },
  { label: "Active dimension weights" },
  { label: "Enforced status", className: "w-40" },
  { label: "Actions", className: "w-36 text-right" },
];

/** Active first, then drafts, then the archived versions (the API lists newest first). */
const orderedVersions = (template: IKPITemplate) => [
  ...template.versions.filter((version) => version.status === "active"),
  ...template.versions.filter((version) => version.status === "draft"),
  ...template.versions.filter((version) => version.status === "historical"),
];

const VERSION_LABELS: Record<IKPITemplateVersion["status"], string> = {
  active: "Active",
  draft: "Draft",
  historical: "Historical",
};

function VersionRow(props: {
  version: IKPITemplateVersion;
  isAdmin: boolean;
  isBusy: boolean;
  onOpen: () => void;
  onEnforce: () => void;
}) {
  const { version, isAdmin, isBusy, onOpen, onEnforce } = props;
  const canEnforce = isAdmin && version.status === "draft";
  return (
    <tr
      className={cn(
        "cursor-pointer hover:bg-layer-1",
        version.status === "active" ? "bg-success-subtle/20" : "bg-layer-1/40"
      )}
      onClick={onOpen}
    >
      <td className="py-3 pr-3 pl-10">
        <div className="flex items-start gap-2">
          <GitBranch className="mt-1 h-3.5 w-3.5 flex-shrink-0 text-accent-primary" />
          <div className="min-w-0 space-y-0.5">
            <div className="flex items-center gap-2">
              <span className="font-mono rounded-full bg-accent-subtle px-2 py-0.5 text-11 font-medium text-accent-primary">
                {version.version}
              </span>
              <span className="text-13 font-medium text-primary">
                {version.version} ({VERSION_LABELS[version.status]})
              </span>
            </div>
            <p className="truncate text-11 text-tertiary">{version.notes || "No notes"}</p>
          </div>
        </div>
      </td>
      <td className="px-3 py-3">
        <WeightChips dimensions={version.dimensions} size="sm" />
      </td>
      <td className="px-3 py-3">
        <span className="flex flex-col gap-1">
          <VersionStatusBadge status={version.status} />
          <span className="flex items-center gap-1 text-11 text-tertiary">
            <CalendarDays className="h-3 w-3" />
            {version.enforced_date
              ? `From ${renderFormattedDate(version.enforced_date)}`
              : `${version.total_weight}% · not enforced`}
          </span>
        </span>
      </td>
      <td className="px-3 py-3 text-right">
        <span className="inline-flex items-center gap-2">
          {canEnforce && (
            <button
              type="button"
              disabled={isBusy || version.total_weight !== 100}
              title={version.total_weight !== 100 ? "Weights must add up to 100% to enforce" : undefined}
              onClick={(event) => {
                event.stopPropagation();
                onEnforce();
              }}
              className="inline-flex items-center gap-1 rounded-md border border-success-subtle bg-success-subtle px-2 py-0.5 text-11 font-medium text-success-primary hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Zap className="h-3 w-3" /> Enforce
            </button>
          )}
          <ChevronRight className="h-4 w-4 text-tertiary" />
        </span>
      </td>
    </tr>
  );
}

export const KPITemplateCatalog = observer(function KPITemplateCatalog(props: Props) {
  const { workspaceSlug, catalog, onOpenVersion, onRefresh } = props;
  const [expanded, setExpanded] = useState<string | null>(null);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const isAdmin = catalog.is_admin;

  const handleDelete = async (template: IKPITemplate) => {
    setBusyKey(template.key);
    try {
      await kpiFrameworkService.deleteTemplate(workspaceSlug, template.key);
      notifySuccess("KPI template deleted", `${template.name} was removed.`);
      await onRefresh();
    } catch (error) {
      notifyError(error, "The KPI template could not be deleted.");
    } finally {
      setBusyKey(null);
    }
  };

  const handleEnforce = async (template: IKPITemplate, version: IKPITemplateVersion) => {
    setBusyKey(template.key);
    try {
      await kpiFrameworkService.enforceVersion(workspaceSlug, template.key, version.id);
      notifySuccess(`${version.version} enforced`, "The previous active version moved to the archive.");
      await onRefresh();
    } catch (error) {
      notifyError(error, "The version could not be enforced.");
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h3 className="text-16 font-semibold text-primary">KPI templates & version catalog</h3>
          <p className="max-w-2xl text-13 text-secondary">
            Expand a template to see its drafts and archived versions. Open any version to configure its dimensions and
            rules. Teamspaces choose their template in their own settings.
          </p>
        </div>
        {isAdmin && (
          <Button variant="primary" onClick={() => setIsCreateOpen(true)}>
            <Plus className="h-3.5 w-3.5" /> Create KPI template
          </Button>
        )}
      </div>

      <div className="overflow-x-auto rounded-lg border border-subtle bg-surface-1">
        <table className="w-full min-w-[900px] table-fixed text-13">
          <TableHead columns={COLUMNS} />
          <tbody className="divide-y divide-subtle">
            {catalog.templates.map((template) => {
              const versions = orderedVersions(template);
              const isExpanded = expanded === template.key && template.is_configured;

              if (!template.is_configured)
                return (
                  <tr key={template.key} className="opacity-70">
                    <td className="px-4 py-3">
                      <div className="space-y-0.5 pl-6">
                        <span className="font-medium text-primary">{template.name}</span>
                        <p className="text-11 text-tertiary">{template.description}</p>
                      </div>
                    </td>
                    <td className="px-3 py-3 text-tertiary">-</td>
                    <td className="px-3 py-3">
                      <span className="rounded-sm bg-layer-1 px-1.5 py-0.5 text-11 text-tertiary">Not configured</span>
                    </td>
                    <td className="px-3 py-3 text-right text-tertiary">-</td>
                  </tr>
                );

              return (
                <Fragment key={template.key}>
                  <tr
                    className={cn("cursor-pointer transition-colors hover:bg-layer-1", {
                      "bg-accent-subtle/30": isExpanded,
                    })}
                    onClick={() => setExpanded(isExpanded ? null : template.key)}
                    aria-expanded={isExpanded}
                  >
                    <td className="px-4 py-3">
                      <div className="flex items-start gap-2">
                        <ChevronDown
                          className={cn("mt-0.5 h-4 w-4 flex-shrink-0 text-accent-primary transition-transform", {
                            "-rotate-90": !isExpanded,
                          })}
                        />
                        <div className="min-w-0 space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-14 font-semibold text-primary">{template.name}</span>
                            {template.is_system && <Lock className="h-3 w-3 text-tertiary" />}
                          </div>
                          <p className="flex flex-wrap items-center gap-1.5 text-11 text-tertiary">
                            <span className="inline-flex items-center gap-1 rounded-full bg-accent-subtle px-1.5 py-0.5 text-accent-primary">
                              <GitBranch className="h-3 w-3" /> {template.versions.length} version
                              {template.versions.length === 1 ? "" : "s"}
                            </span>
                            · Key: <span className="font-mono">{template.key}</span> · {template.teamspace_count}{" "}
                            teamspace{template.teamspace_count === 1 ? "" : "s"}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3 text-12 text-tertiary" colSpan={2}>
                      {template.description}
                    </td>
                    <td className="px-3 py-3 text-right">
                      <span className="inline-flex items-center gap-2">
                        {template.is_system && <span className="text-12 text-tertiary">Default</span>}
                        {template.is_custom && isAdmin && (
                          <button
                            type="button"
                            disabled={busyKey === template.key}
                            className="rounded-sm p-1 text-tertiary hover:bg-layer-1 hover:text-danger-primary"
                            onClick={(event) => {
                              event.stopPropagation();
                              void handleDelete(template);
                            }}
                            aria-label={`Delete ${template.name}`}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </span>
                    </td>
                  </tr>
                  {isExpanded &&
                    (versions.length ? (
                      versions.map((version) => (
                        <VersionRow
                          key={version.id}
                          version={version}
                          isAdmin={isAdmin}
                          isBusy={busyKey === template.key}
                          onOpen={() => onOpenVersion(template.key, version.id)}
                          onEnforce={() => void handleEnforce(template, version)}
                        />
                      ))
                    ) : (
                      <tr className="bg-layer-1/40">
                        <td colSpan={4} className="py-3 pl-14 text-12 text-tertiary">
                          No versions yet.
                        </td>
                      </tr>
                    ))}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>

      <CreateKPITemplateModal
        workspaceSlug={workspaceSlug}
        isOpen={isCreateOpen}
        templates={catalog.templates}
        onClose={() => setIsCreateOpen(false)}
        onCreated={async (template) => {
          await onRefresh();
          setExpanded(template.key);
        }}
      />
    </div>
  );
});
