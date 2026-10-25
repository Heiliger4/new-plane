import { useCallback, useEffect, useMemo, useState } from "react";
import { debounce } from "lodash-es";
import { observer } from "mobx-react";
import { PROJECT_RELEASE_STATUSES } from "@plane/constants";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TProjectReleaseFormData } from "@plane/types";
import { CustomSelect, Input } from "@plane/ui";
import { renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { RichTextEditor } from "@/components/editor/rich-text";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
import { useWorkspace } from "@/hooks/store/use-workspace";
// services
import { WorkspaceService } from "@/services/workspace.service";
// local imports
import { getReleaseErrorMessage, useReleasePermissions } from "../helpers";
import { ReleaseLabelSelect } from "../label-select";
import { ReleaseProgressBar } from "../progress-bar";
import { ReleaseStatusBadge } from "../status-badge";

type Props = { workspaceSlug: string; projectId: string; releaseId: string };

const workspaceService = new WorkspaceService();

function PropertyRow(props: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-8 items-center gap-2">
      <span className="w-32 flex-shrink-0 text-13 text-tertiary">{props.label}</span>
      <div className="min-w-0 flex-1 text-13">{props.children}</div>
    </div>
  );
}

function Counter(props: { label: string; value: number; hint?: string }) {
  return (
    <div className="rounded-md border border-subtle px-3 py-2">
      <div className="text-11 text-tertiary">{props.label}</div>
      <div className="text-18 font-semibold text-primary">
        {props.value}
        {props.hint && <span className="font-normal ml-1 text-12 text-secondary">{props.hint}</span>}
      </div>
    </div>
  );
}

export const ProjectReleaseOverviewRoot = observer(function ProjectReleaseOverviewRoot(props: Props) {
  const { workspaceSlug, projectId, releaseId } = props;
  const { getReleaseById, updateRelease } = useProjectRelease();
  const { getWorkspaceBySlug } = useWorkspace();
  const { canEdit } = useReleasePermissions(workspaceSlug, projectId);
  const release = getReleaseById(releaseId);
  const workspaceId = getWorkspaceBySlug(workspaceSlug)?.id ?? "";
  const [tag, setTag] = useState(release?.tag ?? "");

  useEffect(() => {
    setTag(release?.tag ?? "");
  }, [release?.tag]);

  const update = useCallback(
    async (data: Partial<TProjectReleaseFormData>) => {
      try {
        await updateRelease(workspaceSlug, projectId, releaseId, data);
      } catch (error) {
        setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getReleaseErrorMessage(error) });
      }
    },
    [updateRelease, workspaceSlug, projectId, releaseId]
  );
  const debouncedSaveDescription = useMemo(
    () => debounce((html: string) => void update({ description_html: html }), 1000),
    [update]
  );
  useEffect(() => () => debouncedSaveDescription.flush(), [debouncedSaveDescription]);

  if (!release) return null;

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto flex max-w-[960px] flex-col gap-6 px-page-x py-6">
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-20 font-semibold text-primary">{release.name}</h2>
            {release.tag && (
              <span className="font-mono rounded-md bg-layer-1 px-1.5 py-0.5 text-12 text-secondary">
                {release.tag}
              </span>
            )}
            <ReleaseStatusBadge status={release.status} />
          </div>
          <ReleaseProgressBar progress={release} />
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Counter label="Completed" value={release.completed_issues} hint={`/ ${release.total_issues}`} />
            <Counter label="Progress" value={release.progress} hint="%" />
            <Counter label="Pending" value={release.pending_issues} />
            <Counter label="Cancelled" value={release.cancelled_issues} />
          </div>
        </div>

        <div className="space-y-1 rounded-md border border-subtle p-4">
          <PropertyRow label="Status">
            <CustomSelect
              value={release.status}
              onChange={(status: TProjectReleaseFormData["status"]) => void update({ status })}
              label={<ReleaseStatusBadge status={release.status} />}
              disabled={!canEdit}
              buttonClassName="h-7 px-1"
            >
              {PROJECT_RELEASE_STATUSES.map((status) => (
                <CustomSelect.Option key={status.key} value={status.key}>
                  {status.label}
                </CustomSelect.Option>
              ))}
            </CustomSelect>
          </PropertyRow>
          <PropertyRow label="Tag">
            <Input
              value={tag}
              onChange={(event) => setTag(event.target.value)}
              onBlur={() => tag.trim() !== release.tag && void update({ tag: tag.trim() })}
              placeholder="e.g. v2.3.0"
              maxLength={64}
              disabled={!canEdit}
              mode="true-transparent"
              className="font-mono h-7 w-full px-1 text-13"
            />
          </PropertyRow>
          <PropertyRow label="Target date">
            <div className="h-7">
              <DateDropdown
                value={release.target_date}
                onChange={(date) =>
                  void update({ target_date: date ? (renderFormattedPayloadDate(date) ?? null) : null })
                }
                buttonVariant="transparent-with-text"
                placeholder="Set target date"
                disabled={!canEdit}
                isClearable
              />
            </div>
          </PropertyRow>
          <PropertyRow label="Actual release date">
            <div className="h-7">
              <DateDropdown
                value={release.actual_date}
                onChange={(date) =>
                  void update({ actual_date: date ? (renderFormattedPayloadDate(date) ?? null) : null })
                }
                buttonVariant="transparent-with-text"
                placeholder="Set when released"
                disabled={!canEdit}
                isClearable
              />
            </div>
          </PropertyRow>
          <PropertyRow label="Release lead">
            <div className="h-7">
              <MemberDropdown
                projectId={projectId}
                value={release.lead_id}
                onChange={(leadId) => void update({ lead_id: leadId === release.lead_id ? null : leadId })}
                multiple={false}
                buttonVariant="transparent-with-text"
                placeholder="Set release lead"
                disabled={!canEdit}
                showUserDetails
              />
            </div>
          </PropertyRow>
          <PropertyRow label="Labels">
            <ReleaseLabelSelect
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              value={release.label_ids}
              onChange={(labelIds) => void update({ label_ids: labelIds })}
              disabled={!canEdit}
            />
          </PropertyRow>
        </div>

        <div className="space-y-2">
          <h3 className="text-14 font-medium text-primary">Description</h3>
          <RichTextEditor
            editable={canEdit}
            id={`release-description-${releaseId}`}
            initialValue={release.description_html || "<p></p>"}
            workspaceSlug={workspaceSlug}
            workspaceId={workspaceId}
            projectId={projectId}
            // image uploads need an asset entity type for releases; not supported yet
            disabledExtensions={["image"]}
            onChange={(_json: object, html: string) => debouncedSaveDescription(html)}
            searchMentionCallback={async (payload) =>
              await workspaceService.searchEntity(workspaceSlug, { ...payload, project_id: projectId })
            }
            uploadFile={async () => {
              throw new Error("Images can't be added to release descriptions yet.");
            }}
            duplicateFile={async () => {
              throw new Error("Images can't be added to release descriptions yet.");
            }}
            placeholder="Describe the goals and context of this release…"
            containerClassName="min-h-[160px] rounded-md border border-subtle px-3 py-2"
          />
        </div>
      </div>
    </div>
  );
});
