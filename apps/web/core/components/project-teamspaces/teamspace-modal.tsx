import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
// plane imports
import { Button } from "@plane/propel/button";
import { EmojiPicker, EmojiIconPickerTypes, Logo } from "@plane/propel/emoji-icon-picker";
import { TeamsIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IProjectTeam, TLogoProps, TProjectTeamFormData } from "@plane/types";
import { CustomSelect, EModalPosition, EModalWidth, ModalCore, TextArea } from "@plane/ui";
// components
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { useKPICatalog } from "@/components/kpi/use-kpi-catalog";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { useDepartmentMemberIds, useGlobalTeams } from "./global/use-global-teams";
import { TeamspaceMembersNote } from "./members-note";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  /** when set, the modal edits this teamspace instead of creating one */
  data?: IProjectTeam | null;
};

type TFormValues = {
  global_team_id: string | null;
  description: string;
  logo_props: TLogoProps | undefined;
  lead_ids: string[];
};

const getDefaultValues = (data?: IProjectTeam | null): TFormValues => ({
  global_team_id: data?.global_team_id ?? null,
  description: data?.description ?? "",
  logo_props: data?.logo_props && "in_use" in data.logo_props ? (data.logo_props as TLogoProps) : undefined,
  lead_ids: data?.lead_ids ?? [],
});

const getErrorMessage = (error: unknown) => {
  if (error && typeof error === "object") {
    const values = Object.values(error as Record<string, unknown>).flat();
    const message = values.find((value) => typeof value === "string");
    if (typeof message === "string") return message;
  }
  return "Something went wrong. Please try again.";
};

export const ProjectTeamspaceModal = observer(function ProjectTeamspaceModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, projectId, data } = props;
  // states
  const [isLogoPickerOpen, setIsLogoPickerOpen] = useState(false);
  // router
  const router = useAppRouter();
  // store hooks
  const { createTeamspace, updateTeamspace, getProjectTeamspaceIds, getTeamspaceById } = useProjectTeamspace();
  const {
    getUserDetails,
    project: { getProjectMemberIds, fetchProjectMembers },
  } = useMember();
  const { teams: globalTeams, getTeam } = useGlobalTeams(isOpen ? workspaceSlug : undefined);
  const { getTemplate } = useKPICatalog(workspaceSlug);
  // form
  const {
    control,
    formState: { errors, isSubmitting },
    handleSubmit,
    reset,
    setValue,
    watch,
  } = useForm<TFormValues>({ defaultValues: getDefaultValues(data) });
  const logoValue = watch("logo_props");
  const globalTeamId = watch("global_team_id");
  const globalTeam = getTeam(globalTeamId);
  // a project enables each global teamspace once
  const enabledIds = new Set(
    (getProjectTeamspaceIds(projectId) ?? []).map((id) => getTeamspaceById(id)?.global_team_id).filter(Boolean)
  );
  const available = globalTeams.filter((team) => !enabledIds.has(team.id) || team.id === data?.global_team_id);
  // the members are the project's people in the department; the lead is picked from them
  const allProjectMemberIds = getProjectMemberIds(projectId, true);
  const memberIds = useDepartmentMemberIds(workspaceSlug, projectId, globalTeamId);
  const isLoadingMembers = !memberIds;

  useEffect(() => {
    if (isOpen) reset(getDefaultValues(data));
  }, [isOpen, data, reset]);

  // the pickers need the project's members, which may not be loaded yet
  useEffect(() => {
    if (isOpen && !allProjectMemberIds) void fetchProjectMembers(workspaceSlug, projectId);
  }, [isOpen, allProjectMemberIds, fetchProjectMembers, workspaceSlug, projectId]);

  const handleClose = () => {
    if (isSubmitting) return;
    onClose();
  };

  const onSubmit = async (values: TFormValues) => {
    const payload: TProjectTeamFormData = {
      ...(data ? {} : { global_team_id: values.global_team_id ?? undefined }),
      description: values.description,
      lead_ids: values.lead_ids,
      ...(values.logo_props ? { logo_props: values.logo_props } : {}),
    };
    try {
      if (data) {
        await updateTeamspace(workspaceSlug, projectId, data.id, payload);
        setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: "Teamspace updated." });
        onClose();
      } else {
        const teamspace = await createTeamspace(workspaceSlug, projectId, payload);
        setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: `${teamspace.name} enabled.` });
        onClose();
        router.push(`/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspace.id}`);
      }
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getErrorMessage(error) });
    }
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={handleClose} position={EModalPosition.TOP} width={EModalWidth.XXL}>
      <form onSubmit={(event) => void handleSubmit(onSubmit)(event)}>
        <div className="space-y-5 p-5">
          <h3 className="text-18 font-medium text-secondary">{data ? `Update ${data.name}` : "Enable a teamspace"}</h3>
          <div className="flex w-full items-start gap-2">
            <EmojiPicker
              iconType="lucide"
              isOpen={isLogoPickerOpen}
              handleToggle={(value: boolean) => setIsLogoPickerOpen(value)}
              className="flex flex-shrink-0 items-center justify-center"
              buttonClassName="flex items-center justify-center"
              label={
                <span className="grid h-9 w-9 place-items-center rounded-md bg-surface-2">
                  {logoValue?.in_use ? (
                    <Logo logo={logoValue} size={18} type="lucide" />
                  ) : (
                    <TeamsIcon className="h-4 w-4 text-tertiary" />
                  )}
                </span>
              }
              // the picker emits either an emoji or an icon selection
              onChange={(value: { type: "emoji" | "icon" | "image"; value: unknown }) => {
                const logo =
                  value?.type === "emoji" ? { value: value.value as string } : (value?.value as TLogoProps["icon"]);
                setValue("logo_props", { in_use: value?.type, [value?.type]: logo } as TLogoProps, {
                  shouldDirty: true,
                });
                setIsLogoPickerOpen(false);
              }}
              defaultIconColor={logoValue?.in_use === "icon" ? logoValue?.icon?.color : undefined}
              defaultOpen={logoValue?.in_use === "emoji" ? EmojiIconPickerTypes.EMOJI : EmojiIconPickerTypes.ICON}
            />
            <div className="w-full flex-grow space-y-1">
              <Controller
                control={control}
                name="global_team_id"
                rules={{ validate: (value) => Boolean(value) || "Choose a teamspace." }}
                render={({ field: { value, onChange } }) => (
                  <CustomSelect
                    value={value}
                    disabled={Boolean(data)}
                    label={
                      <span className={globalTeam ? "text-primary" : "text-placeholder"}>
                        {globalTeam?.name ?? data?.name ?? "Choose a teamspace"}
                      </span>
                    }
                    onChange={(next: string) => {
                      onChange(next);
                      // the lead comes from the teamspace's own people
                      setValue("lead_ids", []);
                    }}
                    buttonClassName="h-9 w-full rounded-md border border-subtle px-3 text-14"
                    // the list opens in a portal, so it needs its own width (w-full would span the whole page)
                    optionsClassName="w-[min(28rem,calc(100vw-2rem))]"
                    maxHeight="lg"
                    input
                  >
                    {available.length === 0 && (
                      <p className="px-2 py-1.5 text-12 text-tertiary">
                        Every teamspace is already enabled. Create more in Settings, Teamspaces.
                      </p>
                    )}
                    {available.map((team) => (
                      <CustomSelect.Option key={team.id} value={team.id}>
                        <span className="flex w-full items-center justify-between gap-2">
                          <span className="truncate">{team.name}</span>
                          <span className="text-11 text-tertiary">
                            {team.member_ids.length} {team.member_ids.length === 1 ? "person" : "people"}
                          </span>
                        </span>
                      </CustomSelect.Option>
                    ))}
                  </CustomSelect>
                )}
              />
              <span className="text-11 text-danger-primary">{errors?.global_team_id?.message?.toString()}</span>
            </div>
          </div>
          <Controller
            control={control}
            name="description"
            render={({ field: { value, onChange } }) => (
              <TextArea
                id="teamspace-description"
                name="description"
                placeholder="Include a helpful description for members you add to this teamspace."
                className="min-h-24 w-full resize-none text-14"
                value={value}
                onChange={onChange}
              />
            )}
          />
          <div className="space-y-1.5">
            <span className="text-13 text-secondary">Teamspace leads</span>
            <Controller
              control={control}
              name="lead_ids"
              render={({ field: { value, onChange } }) => (
                <div className="h-9">
                  <MemberDropdown
                    memberIds={memberIds ?? []}
                    disabled={isLoadingMembers || !globalTeamId}
                    value={value}
                    onChange={onChange}
                    multiple
                    buttonVariant="border-with-text"
                    buttonContainerClassName="w-full text-left"
                    buttonClassName="w-full h-9 px-3 text-13"
                    placeholder={
                      !globalTeamId
                        ? "Choose a teamspace first"
                        : isLoadingMembers
                          ? "Loading members..."
                          : "Select teamspace leads"
                    }
                    showUserDetails
                    dropdownArrow
                    dropdownArrowClassName="ml-auto h-3.5 w-3.5"
                  />
                </div>
              )}
            />
          </div>
          <div className="space-y-1.5">
            <span className="text-13 text-secondary">Teamspace members</span>
            <p className="text-13 text-primary">
              {!globalTeam
                ? "Choose a teamspace to see its people."
                : memberIds && memberIds.length > 0
                  ? memberIds.map((id) => getUserDetails(id)?.display_name ?? "Member").join(", ")
                  : null}
            </p>
            <TeamspaceMembersNote
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              departmentName={globalTeam?.name}
              memberIds={memberIds}
            />
          </div>
          {/* both are set on the global teamspace, which every project teamspace of it follows */}
          <div className="grid grid-cols-1 gap-4 border-t border-subtle pt-4 md:grid-cols-2">
            <div className="space-y-1.5">
              <span className="text-13 text-secondary">KPI template</span>
              <div className="flex h-9 items-center rounded-md border border-subtle bg-layer-1 px-3 text-13 text-secondary">
                {globalTeam
                  ? `${getTemplate(globalTeam.kpi_template_key)?.name ?? globalTeam.kpi_template_key} · from ${globalTeam.name}`
                  : "Comes from the teamspace"}
              </div>
            </div>
            <div className="space-y-1.5">
              <span className="text-13 text-secondary">Directors</span>
              <div
                className="flex h-9 items-center truncate rounded-md border border-subtle bg-layer-1 px-3 text-13 text-secondary"
                title="Set in Settings, Directors"
              >
                {!globalTeam
                  ? "Comes from the teamspace"
                  : globalTeam.director_ids.length > 0
                    ? globalTeam.director_ids
                        .map((directorId) => getUserDetails(directorId)?.display_name ?? "Director")
                        .join(", ")
                    : "No director yet"}
              </div>
            </div>
          </div>
          <p className="text-11 text-tertiary">
            Members are scored with the selected KPI template. The leads rate members and the directors, set in
            Settings, Directors, rate the leads.
          </p>
        </div>
        <div className="flex items-center justify-end gap-2 border-t border-subtle px-5 py-4">
          <Button variant="secondary" size="lg" onClick={handleClose} type="button">
            Cancel
          </Button>
          <Button variant="primary" size="lg" type="submit" loading={isSubmitting}>
            {data ? (isSubmitting ? "Updating" : "Update teamspace") : isSubmitting ? "Enabling" : "Enable teamspace"}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
});
