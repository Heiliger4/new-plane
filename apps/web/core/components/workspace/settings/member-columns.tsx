import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";

import { Disclosure } from "@headlessui/react";
import { ImageMinus, ImageUp, KeyRound, Lock, Pencil, RotateCcw, Send, ShieldOff, UserMinus } from "lucide-react";
// plane imports
import { ROLE, EUserPermissions, MEMBER_TRACKER_ELEMENTS } from "@plane/constants";
import { TrashIcon, SuspendedUserIcon } from "@plane/propel/icons";
import { Pill, EPillVariant, EPillSize } from "@plane/propel/pill";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IUser, IWorkspaceMember } from "@plane/types";
// plane ui
import { CustomSelect, PopoverMenu } from "@plane/ui";
// helpers
import { getFileURL, renderFormattedDate } from "@plane/utils";
// components
import { refreshFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
import { useWorkspaceRoles } from "@/components/workspace-roles/use-workspace-roles";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";
import { useConfirm } from "@/components/common/confirm-dialog";
import { UserImageUploadModal } from "@/components/core/modals/user-image-upload-modal";
// services
import { FileService } from "@/services/file.service";
import type { TTelegramConnection } from "@/services/telegram.service";
import { TELEGRAM_STATUS_LABELS, telegramService } from "@/services/telegram.service";
import { twoFactorService } from "@/services/two-factor.service";
import { workspaceRoleService } from "@/services/workspace-role.service";

const fileService = new FileService();

export interface RowData {
  member: IWorkspaceMember;
  role: EUserPermissions;
  is_active: boolean;
}

type NameProps = {
  rowData: RowData;
  workspaceSlug: string;
  isAdmin: boolean;
  currentUser: IUser | undefined;
  setRemoveMemberModal: (rowData: RowData) => void;
  setForcePasswordResetModal: (rowData: RowData) => void;
  setEditMemberModal: (rowData: RowData) => void;
  setResetPasswordModal: (rowData: RowData) => void;
  /** the member's Telegram connection (admins only) */
  telegram?: TTelegramConnection;
  onTelegramChanged?: () => void;
};

type TMemberMenuItem =
  | "edit-details"
  | "change-picture"
  | "remove-picture"
  | "reset-password"
  | "force-password-reset"
  | "reset-two-factor"
  | "disconnect-telegram"
  | "reactivate"
  | "remove";

const MENU_ITEMS: Record<Exclude<TMemberMenuItem, "remove">, { label: string; icon: typeof KeyRound }> = {
  "edit-details": { label: "Edit details", icon: Pencil },
  "change-picture": { label: "Change picture", icon: ImageUp },
  "remove-picture": { label: "Remove picture", icon: ImageMinus },
  "reset-password": { label: "Reset password", icon: Lock },
  "force-password-reset": { label: "Force password change", icon: KeyRound },
  "reset-two-factor": { label: "Reset two-factor", icon: ShieldOff },
  "disconnect-telegram": { label: "Disconnect Telegram", icon: Send },
  reactivate: { label: "Reactivate", icon: RotateCcw },
};

type AccountTypeProps = {
  rowData: RowData;
  workspaceSlug: string;
};

export function NameColumn(props: NameProps) {
  const {
    rowData,
    workspaceSlug,
    isAdmin,
    currentUser,
    setRemoveMemberModal,
    setForcePasswordResetModal,
    setEditMemberModal,
    setResetPasswordModal,
    telegram,
    onTelegramChanged,
  } = props;
  const {
    workspace: { getWorkspaceMemberDetails, reactivateMember, fetchWorkspaceMembers },
  } = useMember();
  const { confirm, dialog } = useConfirm();
  const [isPictureModalOpen, setIsPictureModalOpen] = useState(false);
  // derived values
  const { avatar_url, display_name, email, first_name, id, last_name, is_password_change_required } = rowData.member;
  const isSuspended = rowData.is_active === false;
  const isCurrentUser = id === currentUser?.id;
  const canManage = isAdmin && !isCurrentUser;
  const hasPicture = !!avatar_url && avatar_url.trim() !== "";
  // registered people are never deleted: an admin suspends them, and can reactivate them later
  const menuItems: TMemberMenuItem[] = isSuspended
    ? canManage
      ? ["edit-details", "reactivate"]
      : []
    : [
        ...(canManage ? (["edit-details", "change-picture"] as const) : []),
        ...(canManage && hasPicture ? (["remove-picture"] as const) : []),
        ...(canManage ? (["reset-password", "force-password-reset", "reset-two-factor"] as const) : []),
        ...(isAdmin && telegram?.status === "connected" ? (["disconnect-telegram"] as const) : []),
        "remove",
      ];
  const who = display_name || email;
  const reactivate = async () => {
    const confirmed = await confirm({
      title: `Reactivate ${who}?`,
      content:
        "They can sign in to this workspace again with their role, and get back the projects they were in when they were suspended.",
      confirmText: "Reactivate",
    });
    if (!confirmed) return;
    try {
      const restored = await reactivateMember(workspaceSlug, id);
      onTelegramChanged?.();
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Reactivated",
        message:
          restored > 0
            ? `${who} is active again and back in ${restored} project${restored === 1 ? "" : "s"}.`
            : `${who} is active again. Add them to projects in each project's settings.`,
      });
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not reactivated",
        message: (error as { error?: string } | undefined)?.error ?? "They could not be reactivated.",
      });
    }
  };
  const disconnectTelegram = async () => {
    const confirmed = await confirm({
      title: `Disconnect ${who}'s Telegram?`,
      content: "They stop getting Eaglelion notifications in Telegram right away. Their account isn't changed.",
      confirmText: "Disconnect Telegram",
    });
    if (!confirmed) return;
    const membership = getWorkspaceMemberDetails(id);
    if (!membership) return;
    try {
      await telegramService.disconnectMember(workspaceSlug, membership.id);
      onTelegramChanged?.();
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Telegram disconnected",
        message: `${who} no longer gets mentions in Telegram.`,
      });
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not disconnected",
        message: (error as { error?: string } | undefined)?.error ?? "Telegram could not be disconnected.",
      });
    }
  };
  /** the workspace membership id the admin endpoints take */
  const membershipId = () => {
    const membership = getWorkspaceMemberDetails(id);
    if (!membership) throw new Error("This member could not be found. Reload the page and try again.");
    return membership.id;
  };
  const uploadPicture = async (file: File) => {
    const avatarUrl = await fileService.uploadWorkspaceMemberAvatar(workspaceSlug, membershipId(), file);
    await fetchWorkspaceMembers(workspaceSlug);
    return avatarUrl;
  };
  const removePicture = async () => {
    await fileService.removeWorkspaceMemberAvatar(workspaceSlug, membershipId());
    await fetchWorkspaceMembers(workspaceSlug);
  };
  const confirmRemovePicture = async () => {
    const confirmed = await confirm({
      title: `Remove ${who}'s picture?`,
      content: "They show their initial instead until someone adds a new picture.",
      confirmText: "Remove picture",
    });
    if (!confirmed) return;
    try {
      await removePicture();
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Picture removed", message: `${who} no longer has a picture.` });
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not removed",
        message: (error as { error?: string } | undefined)?.error ?? "The picture could not be removed.",
      });
    }
  };
  const resetTwoFactor = async () => {
    const confirmed = await confirm({
      title: `Reset ${display_name}'s two-factor authentication?`,
      content: "They set up their authenticator app again on their next sign-in.",
      confirmText: "Reset two-factor",
    });
    if (!confirmed) return;
    try {
      await twoFactorService.resetMember(workspaceSlug, id);
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Two-factor reset",
        message: `${display_name} will set up their authenticator app on their next sign-in.`,
      });
    } catch {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not reset",
        message: "Two-factor authentication could not be reset.",
      });
    }
  };
  const handleMenuItem = (item: TMemberMenuItem) => {
    if (item === "remove") setRemoveMemberModal(rowData);
    else if (item === "edit-details") setEditMemberModal(rowData);
    else if (item === "change-picture") setIsPictureModalOpen(true);
    else if (item === "remove-picture") void confirmRemovePicture();
    else if (item === "reset-password") setResetPasswordModal(rowData);
    else if (item === "reset-two-factor") void resetTwoFactor();
    else if (item === "disconnect-telegram") void disconnectTelegram();
    else if (item === "reactivate") void reactivate();
    else setForcePasswordResetModal(rowData);
  };

  return (
    <Disclosure>
      {() => (
        <div className="group relative">
          {dialog}
          {canManage && (
            <UserImageUploadModal
              isOpen={isPictureModalOpen}
              onClose={() => setIsPictureModalOpen(false)}
              title={`${who}'s picture`}
              value={hasPicture ? avatar_url : null}
              uploadImage={uploadPicture}
              removeImage={removePicture}
              handleRemove={async () => setIsPictureModalOpen(false)}
              onSuccess={() => {
                setIsPictureModalOpen(false);
                setToast({
                  type: TOAST_TYPE.SUCCESS,
                  title: "Picture changed",
                  message: `${who}'s picture is updated.`,
                });
              }}
            />
          )}
          <div className="flex w-72 items-center justify-between gap-x-4 gap-y-2">
            <div className="flex flex-1 items-center gap-x-2 gap-y-2">
              {isSuspended ? (
                <div className="rounded-full bg-layer-1">
                  <SuspendedUserIcon className="size-6 text-placeholder" />
                </div>
              ) : avatar_url && avatar_url.trim() !== "" ? (
                <Link href={`/${workspaceSlug}/profile/${id}`}>
                  <span className="relative flex size-6 items-center justify-center rounded-full text-on-color capitalize">
                    <img
                      src={getFileURL(avatar_url)}
                      className="absolute top-0 left-0 h-full w-full rounded-full object-cover"
                      alt={display_name || email}
                    />
                  </span>
                </Link>
              ) : (
                <Link href={`/${workspaceSlug}/profile/${id}`}>
                  <span className="relative flex size-6 items-center justify-center rounded-full bg-layer-3 text-11 text-tertiary capitalize">
                    {(email ?? display_name ?? "?")[0]}
                  </span>
                </Link>
              )}
              <span className={isSuspended ? "text-placeholder" : ""}>
                {first_name} {last_name}
              </span>
              {isAdmin && !isSuspended && is_password_change_required && (
                <Pill variant={EPillVariant.DEFAULT} size={EPillSize.SM} className="border-none">
                  Password change pending
                </Pill>
              )}
            </div>

            {menuItems.length > 0 && (
              <PopoverMenu
                data={menuItems}
                keyExtractor={(item) => item}
                // against the window: the members table scrolls and would cut the menu off below its last row
                popperStrategy="fixed"
                popoverClassName="justify-end"
                buttonClassName="outline-none	origin-center rotate-90 size-8 aspect-square flex-shrink-0 grid place-items-center opacity-0 group-hover:opacity-100 transition-opacity"
                render={(item: TMemberMenuItem) => {
                  const Icon = item === "remove" ? (isCurrentUser ? TrashIcon : UserMinus) : MENU_ITEMS[item].icon;
                  const label = item === "remove" ? (isCurrentUser ? "Leave" : "Suspend") : MENU_ITEMS[item].label;
                  return (
                    <button
                      type="button"
                      className="flex w-full cursor-pointer items-center gap-x-3 text-left"
                      onClick={() => handleMenuItem(item)}
                      data-ph-element={MEMBER_TRACKER_ELEMENTS.WORKSPACE_MEMBER_TABLE_CONTEXT_MENU}
                    >
                      <Icon className="size-3.5 align-middle" /> {label}
                    </button>
                  );
                }}
              />
            )}
          </div>
        </div>
      )}
    </Disclosure>
  );
}

export const AccountTypeColumn = observer(function AccountTypeColumn(props: AccountTypeProps) {
  const { rowData, workspaceSlug } = props;
  // store hooks
  const {
    workspace: { fetchWorkspaceMembers },
  } = useMember();
  const { data: currentUser } = useUser();
  const { data: roles, getMemberRole, mutate: refreshRoles } = useWorkspaceRoles(workspaceSlug);

  // derived values
  const isCurrentUser = currentUser?.id === rowData.member.id;
  const isSuspended = rowData.is_active === false;
  const currentRole = getMemberRole(rowData.member.id);
  const roleLabel = currentRole?.name ?? ROLE[rowData.role];
  const isRoleNonEditable = isCurrentUser || !roles?.can_manage;

  // Workspace roles (Admin, Member, Director, Guest and custom roles) set the Plane base role too
  const handleRoleChange = async (roleId: string) => {
    if (!workspaceSlug || roleId === currentRole?.id) return;
    try {
      await workspaceRoleService.assign(workspaceSlug.toString(), rowData.member.id, roleId);
      await Promise.all([
        refreshRoles(),
        fetchWorkspaceMembers(workspaceSlug.toString()),
        refreshFeaturePermissions(workspaceSlug.toString()),
      ]);
    } catch (err: unknown) {
      const error = err as { error?: string | string[] };
      const errorString = Array.isArray(error?.error) ? error.error[0] : error?.error;
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Error!",
        message: errorString ?? "An error occurred while updating member role. Please try again.",
      });
    }
  };

  return (
    <>
      {isSuspended ? (
        <div className="flex w-32">
          <Pill variant={EPillVariant.DEFAULT} size={EPillSize.SM} className="border-none">
            Suspended
          </Pill>
        </div>
      ) : isRoleNonEditable ? (
        <div className="flex w-32">
          <span>{roleLabel}</span>
        </div>
      ) : (
        <CustomSelect
          value={currentRole?.id}
          onChange={(roleId: string) => void handleRoleChange(roleId)}
          label={
            <div className="flex">
              <span>{roleLabel}</span>
            </div>
          }
          buttonClassName="!px-0 !justify-start hover:bg-surface-1 border-none"
          className="w-32 rounded-md p-0"
          optionsClassName="w-60"
          input
        >
          {roles?.roles.map((role) => (
            <CustomSelect.Option key={role.id} value={role.id}>
              <div className="flex flex-col">
                <span>{role.name}</span>
                {role.key !== role.base_role_label.toLowerCase() && (
                  <span className="text-11 text-tertiary">Based on {role.base_role_label}</span>
                )}
              </div>
            </CustomSelect.Option>
          ))}
        </CustomSelect>
      )}
    </>
  );
});

/** A member's Telegram connection, for admins */
export function TelegramColumn({ connection }: { connection: TTelegramConnection | undefined }) {
  const status = connection?.status ?? "not_connected";
  const tone =
    status === "connected"
      ? "bg-success-subtle text-success-primary"
      : status === "disconnected_by_admin"
        ? "bg-danger-subtle text-danger-primary"
        : "bg-layer-3 text-tertiary";
  const detail =
    status === "connected"
      ? `${connection?.telegram_username ? `@${connection.telegram_username}, ` : ""}since ${renderFormattedDate(connection?.connected_at)}`
      : connection?.disconnected_at
        ? `since ${renderFormattedDate(connection.disconnected_at)}`
        : "";
  return (
    <div className="flex w-44 flex-col">
      <span className={`w-fit rounded-full px-2 py-0.5 text-11 font-medium ${tone}`}>
        {TELEGRAM_STATUS_LABELS[status]}
      </span>
      {detail && <span className="mt-0.5 truncate text-11 text-tertiary">{detail}</span>}
    </div>
  );
}
