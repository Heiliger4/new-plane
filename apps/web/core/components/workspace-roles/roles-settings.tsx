import { Fragment, useMemo, useState } from "react";
import { observer } from "mobx-react";
import {
  CalendarClock,
  Check,
  Crown,
  FileText,
  FolderKanban,
  Gauge,
  KeyRound,
  LayoutDashboard,
  Lock,
  Minus,
  Pencil,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Trophy,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IFeaturePermission, IWorkspaceRole, TWorkspaceRoleFormData } from "@plane/types";
import { AlertModalCore, Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { BRAND, GOLD_TEXT, rgb } from "@/components/branding/eaglelion";
import { getErrorMessage } from "@/components/performance/utils";
// services
import { workspaceRoleService } from "@/services/workspace-role.service";
// local imports
import { WorkspaceRoleModal } from "./role-modal";
import { refreshFeaturePermissions } from "./use-feature-permissions";
import { useWorkspaceRoles } from "./use-workspace-roles";

const notifyError = (error: unknown, fallback: string) =>
  setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: getErrorMessage(error, fallback) });

const GROUP_ICONS: Record<string, LucideIcon> = {
  "executive dashboard": LayoutDashboard,
  "engineering kpis": Gauge,
  projects: FolderKanban,
  pages: FileText,
  performance: Trophy,
  "ai assistant": Sparkles,
  deadlines: CalendarClock,
  administration: ShieldCheck,
};

/** Each role gets a colour from the brand: Admin maroon, C-Suite gold, the rest in turn. */
const ROLE_COLOURS: Record<string, string> = { admin: BRAND.maroon, ceo: BRAND.gold, member: BRAND.rose };
const OTHER_COLOURS = [BRAND.bronze, BRAND.sand, BRAND.rust, BRAND.wine];
const roleColour = (role: IWorkspaceRole, index: number) =>
  ROLE_COLOURS[role.key] ?? (role.base_role === 5 ? "150,140,140" : OTHER_COLOURS[index % OTHER_COLOURS.length]);

const BASE_ROLE_HINT: Record<number, string> = {
  20: "Full access to the workspace",
  15: "Works in the projects they join",
  5: "Sees only what's shared with them",
};

type TCellState = "granted" | "always" | "off" | "reserved" | "blocked";

const cellState = (role: IWorkspaceRole, permission: IFeaturePermission): TCellState => {
  if (permission.exclusive_to && permission.exclusive_to !== role.key) return "reserved";
  // held only where ticked: a box for every role, Admin included
  if (permission.explicit) {
    if (role.base_role === 5 && !permission.allow_guest) return "blocked";
    return role.permissions.includes(permission.key) ? "granted" : "off";
  }
  if (role.is_locked && !permission.exclusive_to) return "always";
  if (permission.exclusive_to) return role.permissions.includes(permission.key) ? "always" : "reserved";
  if (role.base_role === 5 && !permission.allow_guest) return "blocked";
  return role.permissions.includes(permission.key) ? "granted" : "off";
};

/** Roles × permissions: role cards on top, then a matrix where a tick grants a permission to a role. */
export const WorkspaceRolesSettings = observer(function WorkspaceRolesSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, mutate } = useWorkspaceRoles(workspaceSlug);
  const [modal, setModal] = useState<{ open: boolean; role: IWorkspaceRole | null }>({ open: false, role: null });
  const [busy, setBusy] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [focusedRoleId, setFocusedRoleId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<{ role: IWorkspaceRole | null; isSubmitting: boolean }>({
    role: null,
    isSubmitting: false,
  });

  const groups = useMemo(() => {
    const search = query.trim().toLowerCase();
    return (data?.permissions ?? [])
      .filter(
        (permission) =>
          !search ||
          permission.label.toLowerCase().includes(search) ||
          permission.description.toLowerCase().includes(search) ||
          permission.group.toLowerCase().includes(search)
      )
      .reduce<Record<string, IFeaturePermission[]>>((acc, permission) => {
        (acc[permission.group] ??= []).push(permission);
        return acc;
      }, {});
  }, [data?.permissions, query]);

  if (!data)
    return (
      <Loader className="space-y-3">
        <Loader.Item height="140px" />
        <Loader.Item height="360px" />
      </Loader>
    );

  const canManage = data.can_manage;
  const totalPermissions = data.permissions.length;
  const colours = new Map(data.roles.map((role, index) => [role.id, roleColour(role, index)]));

  const cellHint: Record<TCellState, string | undefined> = {
    granted: undefined,
    off: undefined,
    always: "Always on for this role",
    reserved: "Reserved for another role",
    blocked: "Not available to Guest-based roles",
  };

  const togglePermission = async (role: IWorkspaceRole, key: string) => {
    const permissions = role.permissions.includes(key)
      ? role.permissions.filter((item) => item !== key)
      : [...role.permissions, key];
    setBusy(`${role.id}:${key}`);
    try {
      await workspaceRoleService.update(workspaceSlug, role.id, { permissions });
      await Promise.all([mutate(), refreshFeaturePermissions(workspaceSlug)]);
    } catch (error) {
      notifyError(error, "The permission could not be changed.");
    } finally {
      setBusy(null);
    }
  };

  const handleSave = async (formData: TWorkspaceRoleFormData) => {
    try {
      if (modal.role) {
        await workspaceRoleService.update(workspaceSlug, modal.role.id, {
          name: formData.name,
          description: formData.description,
          permissions: formData.permissions,
        });
      } else {
        await workspaceRoleService.create(workspaceSlug, formData);
      }
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Role saved", message: `${formData.name} is ready to assign.` });
      await Promise.all([mutate(), refreshFeaturePermissions(workspaceSlug)]);
      return true;
    } catch (error) {
      notifyError(error, "The role could not be saved.");
      return false;
    }
  };

  const handleDelete = async (role: IWorkspaceRole) => {
    try {
      await workspaceRoleService.remove(workspaceSlug, role.id);
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Role deleted",
        message: "Its members moved to the built-in role for its base role.",
      });
      if (focusedRoleId === role.id) setFocusedRoleId(null);
      await mutate();
    } catch (error) {
      notifyError(error, "The role could not be deleted.");
    }
  };

  const confirmDelete = async () => {
    if (!deleting.role) return;
    setDeleting((prev) => ({ ...prev, isSubmitting: true }));
    await handleDelete(deleting.role);
    setDeleting({ role: null, isSubmitting: false });
  };

  const grantedCount = (role: IWorkspaceRole) =>
    data.permissions.filter((permission) => {
      const state = cellState(role, permission);
      return state === "granted" || state === "always";
    }).length;

  return (
    <div className="space-y-6">
      {/* roles at a glance */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="text-14 font-semibold text-primary">Roles</h4>
            <p className="text-12 text-tertiary">
              {data.roles.length} roles · {data.roles.reduce((sum, role) => sum + role.member_count, 0)} people
              assigned. Click a role to highlight it below.
            </p>
          </div>
          {canManage ? (
            <Button variant="primary" onClick={() => setModal({ open: true, role: null })}>
              <Plus className="h-3.5 w-3.5" /> Create role
            </Button>
          ) : (
            <span className="flex items-center gap-1.5 rounded-full border border-subtle bg-layer-1 px-3 py-1 text-12 text-secondary">
              <Lock className="h-3 w-3" /> View only
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-5">
          {data.roles.map((role) => {
            const colour = colours.get(role.id) ?? BRAND.maroon;
            const granted = grantedCount(role);
            const isFocused = focusedRoleId === role.id;
            const hasExclusive = data.permissions.some((permission) => permission.exclusive_to === role.key);
            return (
              <div
                key={role.id}
                className={cn(
                  "group pointer-events-none relative flex flex-col gap-3 overflow-hidden rounded-xl border bg-layer-1 p-4 text-left transition-all hover:-translate-y-0.5",
                  isFocused ? "border-transparent" : "border-subtle hover:border-strong"
                )}
                style={{
                  backgroundImage: `radial-gradient(ellipse 80% 80% at 100% 0%, ${rgb(colour, isFocused ? 0.22 : 0.1)}, transparent 70%)`,
                  boxShadow: isFocused ? `0 0 0 1.5px ${rgb(colour, 0.85)}` : undefined,
                }}
              >
                <button
                  type="button"
                  className="pointer-events-auto absolute inset-0 cursor-pointer rounded-xl"
                  onClick={() => setFocusedRoleId(isFocused ? null : role.id)}
                  aria-pressed={isFocused}
                  aria-label={`Highlight ${role.name} in the permissions table`}
                />
                <span aria-hidden className="absolute inset-x-0 top-0 h-0.5" style={{ background: rgb(colour, 0.8) }} />
                <div className="flex items-start gap-3">
                  <span
                    className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-lg text-16 font-bold"
                    style={{
                      background: rgb(colour, 0.18),
                      color: rgb(colour),
                      border: `1px solid ${rgb(colour, 0.4)}`,
                    }}
                  >
                    {hasExclusive ? <Crown className="h-4 w-4" /> : role.name.charAt(0).toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-14 font-semibold text-primary">{role.name}</span>
                      {role.is_locked && <Lock className="h-3 w-3 flex-shrink-0 text-tertiary" />}
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-1">
                      <span className="rounded-sm bg-layer-2 px-1.5 py-px text-10 font-medium text-secondary">
                        {role.base_role_label} access
                      </span>
                      <span
                        className="rounded-sm px-1.5 py-px text-10 font-medium"
                        style={{ background: rgb(colour, 0.14), color: rgb(colour) }}
                      >
                        {role.is_system ? "Built-in" : "Custom"}
                      </span>
                    </div>
                  </div>
                  {canManage && role.is_deletable && (
                    <div className="flex items-center gap-0.5 opacity-60 transition-opacity group-hover:opacity-100">
                      {!role.is_system && (
                        <button
                          type="button"
                          className="pointer-events-auto relative rounded-md p-1.5 text-tertiary hover:bg-layer-2 hover:text-primary"
                          onClick={(event) => {
                            event.stopPropagation();
                            setModal({ open: true, role });
                          }}
                          aria-label={`Edit ${role.name}`}
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                      )}
                      <button
                        type="button"
                        className="pointer-events-auto relative rounded-md p-1.5 text-tertiary hover:bg-layer-2 hover:text-danger-primary"
                        onClick={(event) => {
                          event.stopPropagation();
                          setDeleting({ role, isSubmitting: false });
                        }}
                        aria-label={`Delete ${role.name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                <p className="line-clamp-2 min-h-[2rem] text-12 text-secondary">
                  {role.description || BASE_ROLE_HINT[role.base_role]}
                </p>

                <div className="mt-auto space-y-1.5">
                  <div className="flex items-center justify-between text-11">
                    <span className="flex items-center gap-1 text-secondary">
                      <Users className="h-3 w-3" /> {role.member_count} {role.member_count === 1 ? "person" : "people"}
                    </span>
                    <span className="text-tertiary tabular-nums">
                      {granted}/{totalPermissions} permissions
                    </span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-layer-2">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${totalPermissions ? (granted / totalPermissions) * 100 : 0}%`,
                        background: `linear-gradient(to right, ${rgb(colour, 0.6)}, ${rgb(colour)})`,
                      }}
                    />
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* permissions matrix */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="text-14 font-semibold text-primary">Permissions</h4>
            <p className="text-12 text-tertiary">
              {canManage
                ? "Tick a box to give a role that permission. Changes save at once."
                : "What each role can do."}
            </p>
          </div>
          <label className="flex w-full items-center gap-2 rounded-lg border border-subtle bg-layer-1 px-3 py-1.5 sm:w-64">
            <Search className="h-3.5 w-3.5 text-placeholder" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search permissions"
              className="w-full bg-transparent text-12 text-primary outline-none placeholder:text-placeholder"
            />
          </label>
        </div>

        <div className="max-w-full overflow-x-auto rounded-xl border border-subtle bg-surface-1">
          <table className="w-full min-w-max border-separate border-spacing-0 text-13">
            <thead>
              <tr>
                <th className="sticky left-0 z-20 w-72 min-w-72 border-r border-b border-subtle bg-layer-1 px-4 py-3 text-left text-11 font-semibold tracking-wide text-tertiary uppercase">
                  Permission
                </th>
                {data.roles.map((role) => {
                  const colour = colours.get(role.id) ?? BRAND.maroon;
                  const isFocused = focusedRoleId === role.id;
                  return (
                    <th
                      key={role.id}
                      className="w-32 min-w-32 border-b border-subtle bg-layer-1 px-2 py-3 text-center"
                      style={isFocused ? { background: rgb(colour, 0.14) } : undefined}
                    >
                      <button
                        type="button"
                        onClick={() => setFocusedRoleId(isFocused ? null : role.id)}
                        className="inline-flex flex-col items-center gap-0.5"
                      >
                        <span className="flex items-center gap-1.5 text-13 font-semibold text-primary">
                          <span className="h-2 w-2 rounded-full" style={{ background: rgb(colour) }} />
                          {role.name}
                        </span>
                        <span className="font-normal flex items-center gap-1 text-11 text-tertiary">
                          <Users className="h-3 w-3" /> {role.member_count}
                        </span>
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {Object.keys(groups).length === 0 && (
                <tr>
                  <td
                    colSpan={data.roles.length + 1}
                    className="sticky left-0 px-4 py-10 text-left text-13 text-tertiary"
                  >
                    No permission matches “{query}”.
                  </td>
                </tr>
              )}
              {Object.entries(groups).map(([group, permissions]) => {
                const GroupIcon = GROUP_ICONS[group.toLowerCase()] ?? KeyRound;
                return (
                  <Fragment key={group}>
                    <tr>
                      <td
                        className="sticky left-0 z-10 border-r border-b border-subtle bg-layer-1 px-4 py-2"
                        style={{ boxShadow: `inset 3px 0 0 ${rgb(BRAND.gold, 0.6)}` }}
                      >
                        <span className="flex items-center gap-2 text-11 font-semibold tracking-wide text-secondary uppercase">
                          <GroupIcon className={`h-3.5 w-3.5 ${GOLD_TEXT}`} />
                          {group}
                          <span className="font-normal tracking-normal text-tertiary normal-case">
                            · {permissions.length}
                          </span>
                        </span>
                      </td>
                      <td colSpan={data.roles.length} className="border-b border-subtle bg-layer-1" />
                    </tr>
                    {permissions.map((permission) => (
                      <tr key={permission.key} className="group/row">
                        <td className="sticky left-0 z-10 border-r border-b border-subtle bg-surface-1 px-4 py-2.5 group-hover/row:bg-layer-1">
                          <div className="flex items-center gap-1.5 text-13 font-medium text-primary">
                            {permission.label}
                            {permission.exclusive_to && (
                              <span
                                className="flex items-center gap-0.5 rounded-sm px-1 py-px text-10 font-semibold uppercase"
                                style={{ background: rgb(BRAND.gold, 0.14), color: rgb(BRAND.gold) }}
                              >
                                <Crown className="h-2.5 w-2.5" /> {permission.exclusive_to} only
                              </span>
                            )}
                          </div>
                          {permission.description && (
                            <p
                              className="mt-0.5 line-clamp-1 max-w-64 text-11 text-tertiary"
                              title={permission.description}
                            >
                              {permission.description}
                            </p>
                          )}
                        </td>
                        {data.roles.map((role) => {
                          const colour = colours.get(role.id) ?? BRAND.maroon;
                          const state = cellState(role, permission);
                          const isBusy = busy === `${role.id}:${permission.key}`;
                          const toggleable = canManage && (state === "granted" || state === "off");
                          const isFocused = focusedRoleId === role.id;
                          return (
                            <td
                              key={role.id}
                              className="border-b border-subtle px-2 py-2.5 text-center group-hover/row:bg-layer-1"
                              style={isFocused ? { background: rgb(colour, 0.07) } : undefined}
                            >
                              <button
                                type="button"
                                disabled={!toggleable || isBusy}
                                onClick={() => void togglePermission(role, permission.key)}
                                title={cellHint[state]}
                                aria-label={`${permission.label} for ${role.name}`}
                                aria-pressed={state === "granted" || state === "always"}
                                className={cn(
                                  "inline-flex h-6 w-6 items-center justify-center rounded-md border transition-all",
                                  toggleable && "hover:scale-110",
                                  isBusy && "animate-pulse",
                                  !toggleable && "cursor-default",
                                  state === "off" && "border-strong hover:bg-layer-2"
                                )}
                                style={
                                  state === "granted"
                                    ? { background: rgb(colour), borderColor: rgb(colour), color: "white" }
                                    : state === "always"
                                      ? {
                                          background: rgb(colour, 0.2),
                                          borderColor: rgb(colour, 0.45),
                                          color: rgb(colour),
                                        }
                                      : state === "off"
                                        ? undefined
                                        : { borderColor: "transparent", opacity: 0.35 }
                                }
                              >
                                {state === "granted" && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
                                {state === "always" && <Lock className="h-3 w-3" />}
                                {(state === "reserved" || state === "blocked") && (
                                  <Minus className="h-3 w-3 text-tertiary" />
                                )}
                              </button>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-11 text-tertiary">
          <span className="flex items-center gap-1.5">
            <span
              className="flex h-4 w-4 items-center justify-center rounded-sm text-white"
              style={{ background: rgb(BRAND.maroon) }}
            >
              <Check className="h-2.5 w-2.5" strokeWidth={3} />
            </span>
            Granted
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-4 w-4 rounded-sm border border-strong" /> Not granted
          </span>
          <span className="flex items-center gap-1.5">
            <span
              className="flex h-4 w-4 items-center justify-center rounded-sm"
              style={{ background: rgb(BRAND.maroon, 0.2), color: rgb(BRAND.maroon) }}
            >
              <Lock className="h-2.5 w-2.5" />
            </span>
            Always on (Admin, or a role's reserved permission)
          </span>
          <span className="flex items-center gap-1.5">
            <Minus className="h-3.5 w-3.5" /> Not available to this role
          </span>
        </div>
      </section>

      <AlertModalCore
        isOpen={!!deleting.role}
        handleClose={() => !deleting.isSubmitting && setDeleting({ role: null, isSubmitting: false })}
        handleSubmit={() => void confirmDelete()}
        isSubmitting={deleting.isSubmitting}
        title="Delete role"
        content={
          <>
            Delete <span className="font-medium text-primary">{deleting.role?.name}</span>? Its{" "}
            {deleting.role?.member_count ?? 0} member(s) go back to {deleting.role?.base_role_label}.
          </>
        }
      />

      <WorkspaceRoleModal
        isOpen={modal.open}
        role={modal.role}
        permissions={data.permissions}
        onClose={() => setModal({ open: false, role: null })}
        onSubmit={handleSave}
      />
    </div>
  );
});
