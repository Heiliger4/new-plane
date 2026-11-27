import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { FolderKanban, Gauge, Pencil, Plus, ShieldCheck, Star, Trash2, UserPlus, Users } from "lucide-react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { Tooltip } from "@plane/propel/tooltip";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IGlobalTeam, TGlobalTeamFormData } from "@plane/types";
import { AlertModalCore, Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { KPITemplateSelect } from "@/components/kpi/template-select";
import { useKPICatalog } from "@/components/kpi/use-kpi-catalog";
import { getErrorMessage } from "@/components/performance/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { GlobalTeamModal } from "./global-team-modal";
import { workItemAccessLabel } from "./work-item-access";
import { GlobalTeamSelect } from "./global-team-select";
import { globalTeamService, useGlobalTeams } from "./use-global-teams";

const notifyError = (error: unknown, fallback: string) =>
  setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: getErrorMessage(error, fallback) });

/** Workspace members who can be in a global teamspace (not guests). */
export const useTeamableMemberIds = () => {
  const {
    workspace: { workspaceMemberIds, getWorkspaceMemberDetails },
  } = useMember();
  return (workspaceMemberIds ?? []).filter((id) => (getWorkspaceMemberDetails(id)?.role ?? 0) >= 15);
};

const TeamCard = observer(function TeamCard(props: {
  team: IGlobalTeam;
  workspaceSlug: string;
  isAdmin: boolean;
  memberIds: string[];
  onTemplateChange: (templateKey: string) => void;
  onEdit: () => void;
  onDelete: () => void;
  onMembersChange: (memberIds: string[]) => void;
  onMakeDefault: () => void;
}) {
  const {
    team,
    workspaceSlug,
    isAdmin,
    memberIds,
    onTemplateChange,
    onEdit,
    onDelete,
    onMembersChange,
    onMakeDefault,
  } = props;
  const { getUserDetails } = useMember();
  const { getTemplate } = useKPICatalog(workspaceSlug);
  return (
    <div className="group flex flex-col rounded-xl border border-subtle bg-surface-1 p-4 transition-shadow hover:shadow-raised-100">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-lg bg-accent-subtle text-14 font-semibold text-accent-primary">
            {team.name.charAt(0).toUpperCase()}
          </span>
          <div className="min-w-0">
            <p className="flex items-center gap-2 truncate text-14 font-semibold text-primary">
              {team.name}
              {team.is_default && (
                <span className="rounded-sm bg-success-subtle px-1.5 py-0.5 text-10 font-medium text-success-primary">
                  Default
                </span>
              )}
            </p>
            {team.description && <p className="truncate text-12 text-tertiary">{team.description}</p>}
            <div className="mt-1 flex flex-wrap items-center gap-1">
              <Link
                href={`/${workspaceSlug}/settings/teamspaces/${team.id}/permissions`}
                className={cn(
                  "inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-10 font-medium hover:underline",
                  team.can_create_work_items ? "bg-success-subtle text-success-primary" : "bg-layer-2 text-secondary"
                )}
                title="What its people can do with work items: open its permissions"
              >
                Work items: {workItemAccessLabel(team)}
              </Link>
              {team.can_decide_intake && (
                <p
                  className="inline-flex items-center gap-1 rounded-sm bg-accent-subtle px-1.5 py-0.5 text-10 font-medium text-accent-primary"
                  title="Its people accept or decline intake work items in the projects this teamspace works on"
                >
                  Decides intake
                </p>
              )}
              {team.appear_on_dashboard && (
                <p
                  className="inline-flex items-center gap-1 rounded-sm bg-layer-2 px-1.5 py-0.5 text-10 font-medium text-secondary"
                  title="This teamspace appears on the dashboard"
                >
                  On dashboard
                </p>
              )}
            </div>
          </div>
        </div>
        {isAdmin && (
          <div className="flex items-center gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100">
            {!team.is_default && (
              <Tooltip tooltipContent="Make default">
                <button
                  type="button"
                  onClick={onMakeDefault}
                  className="rounded-md p-1.5 text-tertiary hover:bg-layer-1 hover:text-primary"
                  aria-label="Make default"
                >
                  <Star className="h-3.5 w-3.5" />
                </button>
              </Tooltip>
            )}
            <Tooltip tooltipContent="Permissions">
              <Link
                href={`/${workspaceSlug}/settings/teamspaces/${team.id}/permissions`}
                className="rounded-md p-1.5 text-tertiary hover:bg-layer-1 hover:text-primary"
                aria-label="Permissions"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
              </Link>
            </Tooltip>
            <Tooltip tooltipContent="Edit">
              <button
                type="button"
                onClick={onEdit}
                className="rounded-md p-1.5 text-tertiary hover:bg-layer-1 hover:text-primary"
                aria-label="Edit"
              >
                <Pencil className="h-3.5 w-3.5" />
              </button>
            </Tooltip>
            <Tooltip tooltipContent={team.project_ids.length ? "Disable it in its projects first" : "Delete"}>
              <button
                type="button"
                onClick={onDelete}
                disabled={team.project_ids.length > 0}
                className="rounded-md p-1.5 text-tertiary hover:bg-layer-1 hover:text-danger-primary disabled:cursor-not-allowed disabled:opacity-40"
                aria-label="Delete"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </Tooltip>
          </div>
        )}
      </div>

      <div className="mt-4 flex items-center gap-4 text-12 text-secondary">
        <span className="flex items-center gap-1.5">
          <Users className="h-3.5 w-3.5 text-tertiary" />
          {team.member_ids.length} {team.member_ids.length === 1 ? "person" : "people"}
        </span>
        <span className="flex items-center gap-1.5">
          <FolderKanban className="h-3.5 w-3.5 text-tertiary" />
          {team.project_ids.length} project{team.project_ids.length === 1 ? "" : "s"}
        </span>
        <span className="ml-auto flex items-center gap-1.5" title="KPI template its people are scored with">
          <Gauge className="h-3.5 w-3.5 text-tertiary" />
          {isAdmin ? (
            <KPITemplateSelect
              workspaceSlug={workspaceSlug}
              value={team.kpi_template_key}
              onChange={onTemplateChange}
              buttonClassName="h-6 px-2 text-12"
            />
          ) : (
            (getTemplate(team.kpi_template_key)?.name ?? team.kpi_template_key)
          )}
        </span>
      </div>

      <div className="mt-3 flex items-center justify-between gap-3 border-t border-subtle pt-3">
        {team.member_ids.length ? (
          <span className="flex min-w-0 items-center gap-2">
            <ButtonAvatars showTooltip userIds={team.member_ids} />
            {team.member_ids.length <= 2 && (
              <span className="truncate text-12 text-secondary">
                {team.member_ids.map((id) => getUserDetails(id)?.display_name ?? "Member").join(", ")}
              </span>
            )}
          </span>
        ) : (
          <span className="text-12 text-tertiary">Nobody yet</span>
        )}
        {isAdmin && (
          <div className="h-6 flex-shrink-0">
            <MemberDropdown
              memberIds={memberIds}
              value={team.member_ids}
              onChange={(value) => onMembersChange(value)}
              multiple
              buttonVariant="border-with-text"
              placeholder="Manage"
              button={<span className="text-12 font-medium text-accent-primary">Manage people</span>}
            />
          </div>
        )}
      </div>
    </div>
  );
});

/**
 * Workspace-wide teamspaces (Frontend, Backend, DBA...). Projects enable them; their people are the only
 * ones who can join the matching project teamspaces.
 */
export const GlobalTeamsSettings = observer(function GlobalTeamsSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { teams, unassignedMemberIds, isLoading, mutate } = useGlobalTeams(workspaceSlug);
  const { allowPermissions } = useUserPermissions();
  const { getUserDetails } = useMember();
  const teamableIds = useTeamableMemberIds();
  // a person is in one teamspace: each team's picker offers its own people and those in no team yet
  const placed = new Set(teams.flatMap((team) => team.member_ids));
  const pickableFor = (team: IGlobalTeam) =>
    teamableIds.filter((id) => !placed.has(id) || team.member_ids.includes(id));
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const [editing, setEditing] = useState<{ open: boolean; team: IGlobalTeam | null }>({ open: false, team: null });
  const [deleting, setDeleting] = useState<{ team: IGlobalTeam | null; isSubmitting: boolean }>({
    team: null,
    isSubmitting: false,
  });

  const save = async (team: IGlobalTeam | null, data: TGlobalTeamFormData) => {
    try {
      const next = team
        ? await globalTeamService.updateGlobalTeam(workspaceSlug, team.id, data)
        : await globalTeamService.createGlobalTeam(workspaceSlug, data);
      await mutate(next, { revalidate: false });
      return true;
    } catch (error) {
      notifyError(error, "The teamspace could not be saved.");
      return false;
    }
  };

  const confirmDelete = async () => {
    if (!deleting.team) return;
    setDeleting((prev) => ({ ...prev, isSubmitting: true }));
    try {
      await globalTeamService.deleteGlobalTeam(workspaceSlug, deleting.team.id);
      await mutate();
      setDeleting({ team: null, isSubmitting: false });
    } catch (error) {
      notifyError(error, "The teamspace could not be deleted.");
      setDeleting((prev) => ({ ...prev, isSubmitting: false }));
    }
  };

  if (isLoading && teams.length === 0)
    return (
      <Loader className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Loader.Item height="150px" />
        <Loader.Item height="150px" />
      </Loader>
    );

  return (
    <div className="space-y-5">
      {isAdmin && (
        <div className="flex justify-end">
          <Button variant="primary" prependIcon={<Plus />} onClick={() => setEditing({ open: true, team: null })}>
            New teamspace
          </Button>
        </div>
      )}

      {unassignedMemberIds.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-warning-subtle">
          <div className="flex items-center gap-2 bg-warning-subtle/40 px-4 py-2.5">
            <UserPlus className="h-4 w-4 flex-shrink-0 text-warning-primary" />
            <span className="text-13 font-medium text-primary">
              {unassignedMemberIds.length} {unassignedMemberIds.length === 1 ? "person isn't" : "people aren't"} in a
              teamspace yet
            </span>
          </div>
          <ul className="divide-y divide-subtle">
            {unassignedMemberIds.map((id) => {
              const user = getUserDetails(id);
              return (
                <li key={id} className="flex items-center gap-3 px-4 py-2">
                  <ButtonAvatars showTooltip={false} userIds={id} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-13 text-primary">{user?.display_name ?? "Member"}</span>
                    {user?.email && <span className="block truncate text-11 text-tertiary">{user.email}</span>}
                  </span>
                  {isAdmin && (
                    <GlobalTeamSelect
                      workspaceSlug={workspaceSlug}
                      value={null}
                      onChange={(teamId) => {
                        const team = teams.find((item) => item.id === teamId);
                        if (team) void save(team, { member_ids: [...team.member_ids, id] });
                      }}
                      className="w-40"
                    />
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {teams.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-subtle px-6 py-12 text-center">
          <Users className="h-6 w-6 text-tertiary" />
          <p className="text-14 font-medium text-primary">No teamspaces yet</p>
          <p className="max-w-sm text-13 text-tertiary">
            Create your teams, like Frontend, Backend or DBA. Projects then choose which ones they use.
          </p>
        </div>
      ) : (
        <div className={cn("grid grid-cols-1 gap-4 md:grid-cols-2")}>
          {teams.map((team) => (
            <TeamCard
              key={team.id}
              team={team}
              workspaceSlug={workspaceSlug}
              isAdmin={isAdmin}
              memberIds={pickableFor(team)}
              onTemplateChange={(key) => void save(team, { kpi_template_key: key })}
              onEdit={() => setEditing({ open: true, team })}
              onDelete={() => setDeleting({ team, isSubmitting: false })}
              onMakeDefault={() => void save(team, { is_default: true })}
              onMembersChange={(memberIds) => void save(team, { member_ids: memberIds })}
            />
          ))}
        </div>
      )}

      <GlobalTeamModal
        isOpen={editing.open}
        workspaceSlug={workspaceSlug}
        team={editing.team}
        onClose={() => setEditing({ open: false, team: null })}
        onSubmit={(data) => save(editing.team, data)}
      />
      <AlertModalCore
        isOpen={!!deleting.team}
        handleClose={() => !deleting.isSubmitting && setDeleting({ team: null, isSubmitting: false })}
        handleSubmit={() => void confirmDelete()}
        isSubmitting={deleting.isSubmitting}
        title="Delete teamspace"
        content={
          <>
            Delete <span className="font-medium text-primary">{deleting.team?.name}</span>? Its people stay in the
            workspace, without a teamspace until you place them in another one.
            {deleting.team?.is_default && " New members will start in the next teamspace, which becomes the default."}
          </>
        }
      />
    </div>
  );
});
