import { useCallback, useEffect, useMemo, useState } from "react";
import { debounce } from "lodash-es";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ArrowLeft, Share2, Trash2 } from "lucide-react";
// plane imports
import { EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EUserProjectRoles } from "@plane/types";
import { AlertModalCore, Loader } from "@plane/ui";
// components
import { RichTextEditor } from "@/components/editor/rich-text";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { WorkspaceService } from "@/services/workspace.service";
// local imports
import { getTeamPageAccessOption } from "./access";
import { TeamPageShareModal } from "./share-modal";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string; pageId: string };

const workspaceService = new WorkspaceService();

export const TeamspacePageEditor = observer(function TeamspacePageEditor(props: Props) {
  const { workspaceSlug, projectId, teamspaceId, pageId } = props;
  const [isShareOpen, setIsShareOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [title, setTitle] = useState("");
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const router = useAppRouter();
  const { fetchTeamPage, teamPageMap, updateTeamPage, deleteTeamPage } = useProjectTeamspace();
  const { getWorkspaceBySlug } = useWorkspace();
  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const workspaceId = getWorkspaceBySlug(workspaceSlug)?.id ?? "";
  const { error } = useSWR(`PROJECT_TEAMSPACE_PAGE_${pageId}`, () =>
    fetchTeamPage(workspaceSlug, projectId, teamspaceId, pageId)
  );
  const page = teamPageMap[pageId];
  const pagesHref = `/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}/pages`;
  const canEdit = !!page?.can_edit;
  // mirrors the API: only the author or a project admin can delete
  const canDelete = !!page && (page.created_by === currentUser?.id || isAdmin);

  useEffect(() => {
    if (page) setTitle(page.name);
    // only when switching pages; local edits must not be overwritten by our own saves
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page?.id]);

  const save = useCallback(
    async (data: { name?: string; description_html?: string }) => {
      setSaveState("saving");
      try {
        await updateTeamPage(workspaceSlug, projectId, teamspaceId, pageId, data);
        setSaveState("saved");
      } catch {
        setSaveState("error");
      }
    },
    [updateTeamPage, workspaceSlug, projectId, teamspaceId, pageId]
  );
  const debouncedSaveDescription = useMemo(
    () => debounce((html: string) => void save({ description_html: html }), 1000),
    [save]
  );
  useEffect(() => () => debouncedSaveDescription.flush(), [debouncedSaveDescription]);

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await deleteTeamPage(workspaceSlug, projectId, teamspaceId, pageId);
      router.push(pagesHref);
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "The page could not be deleted." });
      setIsDeleting(false);
    }
  };

  if (error)
    return (
      <div className="grid h-full place-items-center p-6 text-center text-13 text-secondary">
        This page doesn&apos;t exist or isn&apos;t shared with you.
      </div>
    );
  if (!page || page.can_edit === undefined)
    return (
      <Loader className="space-y-3 px-page-x py-6">
        <Loader.Item height="40px" width="50%" />
        <Loader.Item height="300px" />
      </Loader>
    );

  const access = getTeamPageAccessOption(page.access_level);

  return (
    <div className="h-full overflow-y-auto">
      {page.can_share && (
        <TeamPageShareModal
          isOpen={isShareOpen}
          onClose={() => setIsShareOpen(false)}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          teamspaceId={teamspaceId}
          pageId={pageId}
        />
      )}
      <AlertModalCore
        isOpen={isDeleteOpen}
        handleClose={() => !isDeleting && setIsDeleteOpen(false)}
        handleSubmit={() => void handleDelete()}
        isSubmitting={isDeleting}
        title="Delete page"
        content="This page and its public link, if any, will be removed."
      />
      <div className="mx-auto max-w-[880px] px-page-x py-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <Link href={pagesHref} className="inline-flex items-center gap-1 text-12 text-tertiary hover:text-primary">
            <ArrowLeft className="h-3 w-3" /> Team pages
          </Link>
          <div className="flex items-center gap-2">
            <span className="text-11 text-tertiary">
              {saveState === "saving"
                ? "Saving…"
                : saveState === "saved"
                  ? "Saved"
                  : saveState === "error"
                    ? "Not saved"
                    : ""}
            </span>
            <span className="flex items-center gap-1 rounded-md bg-layer-1 px-2 py-1 text-12 text-secondary">
              <access.icon className="h-3 w-3" />
              {access.label}
            </span>
            {page.can_share && (
              <Button variant="secondary" size="sm" onClick={() => setIsShareOpen(true)}>
                <Share2 className="h-3 w-3" /> Share
              </Button>
            )}
            {canDelete && (
              <Button variant="secondary" size="sm" onClick={() => setIsDeleteOpen(true)} aria-label="Delete page">
                <Trash2 className="h-3 w-3" />
              </Button>
            )}
          </div>
        </div>
        <input
          className="mb-4 w-full bg-transparent text-24 font-semibold text-primary outline-none placeholder:text-placeholder"
          value={title}
          placeholder="Untitled"
          maxLength={255}
          readOnly={!canEdit}
          onChange={(event) => setTitle(event.target.value)}
          onBlur={() => {
            if (canEdit && title !== page.name) void save({ name: title });
          }}
          aria-label="Page title"
        />
        {canEdit ? (
          <RichTextEditor
            editable
            id={`team-page-${pageId}`}
            initialValue={page.description_html ?? "<p></p>"}
            workspaceSlug={workspaceSlug}
            workspaceId={workspaceId}
            projectId={projectId}
            // image uploads need an asset entity type for team pages; not supported yet
            disabledExtensions={["image"]}
            onChange={(_json: object, html: string) => debouncedSaveDescription(html)}
            searchMentionCallback={async (payload) =>
              await workspaceService.searchEntity(workspaceSlug, { ...payload, project_id: projectId })
            }
            uploadFile={async () => {
              throw new Error("Images can't be added to teamspace pages yet.");
            }}
            duplicateFile={async () => {
              throw new Error("Images can't be added to teamspace pages yet.");
            }}
            placeholder="Write something for your team…"
            containerClassName="min-h-[300px] pl-0"
          />
        ) : (
          <RichTextEditor
            editable={false}
            id={`team-page-${pageId}`}
            initialValue={page.description_html ?? "<p></p>"}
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
