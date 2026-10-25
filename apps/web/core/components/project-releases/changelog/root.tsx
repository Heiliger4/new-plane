import { useCallback, useEffect, useMemo, useState } from "react";
import { debounce } from "lodash-es";
import { observer } from "mobx-react";
// components
import { RichTextEditor } from "@/components/editor/rich-text";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
import { useWorkspace } from "@/hooks/store/use-workspace";
// services
import { WorkspaceService } from "@/services/workspace.service";
// local imports
import { useReleasePermissions } from "../helpers";

type Props = { workspaceSlug: string; projectId: string; releaseId: string };
type TSaveState = "idle" | "saving" | "saved" | "error";

const workspaceService = new WorkspaceService();
const SAVE_LABELS: Record<TSaveState, string> = { idle: "", saving: "Saving…", saved: "Saved", error: "Not saved" };

/** Outward-facing release notes. Edits auto-save a second after typing stops. */
export const ProjectReleaseChangelogRoot = observer(function ProjectReleaseChangelogRoot(props: Props) {
  const { workspaceSlug, projectId, releaseId } = props;
  const [saveState, setSaveState] = useState<TSaveState>("idle");
  const { getReleaseById, updateChangelog } = useProjectRelease();
  const { getWorkspaceBySlug } = useWorkspace();
  const { canEdit } = useReleasePermissions(workspaceSlug, projectId);
  const release = getReleaseById(releaseId);
  const workspaceId = getWorkspaceBySlug(workspaceSlug)?.id ?? "";

  const save = useCallback(
    async (html: string) => {
      setSaveState("saving");
      try {
        await updateChangelog(workspaceSlug, projectId, releaseId, html);
        setSaveState("saved");
      } catch {
        setSaveState("error");
      }
    },
    [updateChangelog, workspaceSlug, projectId, releaseId]
  );
  const debouncedSave = useMemo(() => debounce((html: string) => void save(html), 1000), [save]);
  // never drop the last keystrokes when leaving the tab
  useEffect(() => () => debouncedSave.flush(), [debouncedSave]);

  if (!release) return null;

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[880px] px-page-x py-6">
        <div className="mb-4 flex items-center justify-between gap-2">
          <div>
            <h2 className="text-18 font-semibold text-primary">Changelog</h2>
            <p className="text-12 text-tertiary">
              Release notes for {release.name}
              {release.tag ? ` (${release.tag})` : ""}.
            </p>
          </div>
          <span className="text-11 text-tertiary" aria-live="polite">
            {SAVE_LABELS[saveState]}
          </span>
        </div>
        {canEdit ? (
          <RichTextEditor
            editable
            id={`release-changelog-${releaseId}`}
            initialValue={release.changelog_html || "<p></p>"}
            workspaceSlug={workspaceSlug}
            workspaceId={workspaceId}
            projectId={projectId}
            // image uploads need an asset entity type for releases; not supported yet
            disabledExtensions={["image"]}
            onChange={(_json: object, html: string) => debouncedSave(html)}
            searchMentionCallback={async (payload) =>
              await workspaceService.searchEntity(workspaceSlug, { ...payload, project_id: projectId })
            }
            uploadFile={async () => {
              throw new Error("Images can't be added to changelogs yet.");
            }}
            duplicateFile={async () => {
              throw new Error("Images can't be added to changelogs yet.");
            }}
            placeholder="Write the release notes: highlights, fixes, breaking changes…"
            containerClassName="min-h-[360px] pl-0"
          />
        ) : (
          <RichTextEditor
            editable={false}
            id={`release-changelog-${releaseId}`}
            initialValue={release.changelog_html || "<p></p>"}
            workspaceSlug={workspaceSlug}
            workspaceId={workspaceId}
            projectId={projectId}
            containerClassName="pl-0"
          />
        )}
      </div>
    </div>
  );
});
