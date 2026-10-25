import { useMemo, useState } from "react";
import useSWR from "swr";
import { Search, ShieldCheck, ShieldOff, Smartphone } from "lucide-react";
// plane imports
import { Button, getButtonStyling } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { AlertModalCore, Avatar, Checkbox, Loader, ToggleSwitch } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// services
import type { TTwoFactorTargets, TWorkspaceSecurity } from "@/services/workspace-security.service";
import { workspaceSecurityService } from "@/services/workspace-security.service";

type TFilter = "all" | "required" | "not-required";
type TPending = { targets: TTwoFactorTargets; require: boolean; count: number } | null;

const FILTERS: { key: TFilter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "required", label: "Required" },
  { key: "not-required", label: "Not required" },
];

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "The setting couldn't be changed.";

/**
 * Workspace Settings, Security: which members must sign in with a code from an authenticator app. Nobody is asked
 * unless required here, one member at a time or in bulk. The backend enforces it on every request; a required member
 * without an authenticator is walked through setting one up at their next visit.
 */
export function TwoFactorPolicy(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, error, isLoading, mutate } = useSWR(`WORKSPACE_SECURITY_${workspaceSlug}`, () =>
    workspaceSecurityService.getSecurity(workspaceSlug)
  );
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<TFilter>("all");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [pending, setPending] = useState<TPending>(null);
  const [savingIds, setSavingIds] = useState<Set<string>>(new Set());
  const [isSaving, setIsSaving] = useState(false);

  const visible = useMemo(() => {
    const text = query.trim().toLowerCase();
    return (data?.members ?? []).filter((member) => {
      if (filter === "required" && !member.required) return false;
      if (filter === "not-required" && member.required) return false;
      if (!text) return true;
      return [member.display_name, member.full_name, member.email].some((part) => part?.toLowerCase().includes(text));
    });
  }, [data?.members, query, filter]);

  if (isLoading) {
    return (
      <Loader className="space-y-3">
        <Loader.Item height="110px" />
        <Loader.Item height="320px" />
      </Loader>
    );
  }
  if (error || !data) {
    return (
      <p className="rounded-xl border border-subtle bg-layer-1 px-4 py-6 text-center text-13 text-tertiary">
        The security settings couldn&apos;t be loaded. Only workspace admins can see them.
      </p>
    );
  }

  const setupHref = `/two-factor?setup=1&next_path=${encodeURIComponent(`/${workspaceSlug}/settings/security`)}`;
  const visibleIds = visible.map((member) => member.id);
  const allVisibleSelected = visibleIds.length > 0 && visibleIds.every((id) => selected.has(id));
  const someVisibleSelected = visibleIds.some((id) => selected.has(id));

  const apply = async (targets: TTwoFactorTargets, require: boolean, single?: string) => {
    if (single) setSavingIds((current) => new Set(current).add(single));
    else setIsSaving(true);
    try {
      const next: TWorkspaceSecurity = await workspaceSecurityService.setTwoFactorRequired(
        workspaceSlug,
        targets,
        require
      );
      await mutate(next, { revalidate: false });
      const changed = next.changed ?? 0;
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: require ? "Two-factor sign-in required" : "Two-factor sign-in no longer required",
        message:
          changed === 0
            ? "Nothing needed changing."
            : `${changed} ${changed === 1 ? "member" : "members"} updated. ${
                require
                  ? "Anyone without an authenticator app sets one up at their next visit."
                  : "They sign in with just their password again; their authenticator stays set up."
              }`,
      });
      if (!single) setSelected(new Set());
      setPending(null);
    } catch (saveError) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not changed", message: errorMessage(saveError) });
    } finally {
      if (single)
        setSavingIds((current) => {
          const next = new Set(current);
          next.delete(single);
          return next;
        });
      else setIsSaving(false);
    }
  };

  const toggleSelected = (id: string) =>
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const toggleAllVisible = () =>
    setSelected((current) => {
      const next = new Set(current);
      if (allVisibleSelected) visibleIds.forEach((id) => next.delete(id));
      else visibleIds.forEach((id) => next.add(id));
      return next;
    });

  return (
    <div className="flex flex-col gap-5">
      {/* summary */}
      <div className="rounded-xl border border-subtle bg-layer-1 p-4 sm:p-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex min-w-0 items-start gap-3">
            <span
              className={cn(
                "grid h-10 w-10 flex-shrink-0 place-items-center rounded-lg",
                data.members_required > 0
                  ? "bg-[rgba(34,160,94,0.15)] text-[rgb(34,160,94)]"
                  : "bg-layer-2 text-tertiary"
              )}
            >
              {data.members_required > 0 ? <ShieldCheck className="h-5 w-5" /> : <ShieldOff className="h-5 w-5" />}
            </span>
            <div className="min-w-0">
              <p className="text-14 font-medium text-primary">Two-factor sign-in</p>
              <p className="mt-1 text-12 text-tertiary">
                Nobody is asked for a code unless you require it here. Required members sign in with their password and
                a 6-digit code from an authenticator app (Google Authenticator, Microsoft Authenticator, Authy…).
              </p>
            </div>
          </div>
          <div className="flex flex-shrink-0 gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={!data.available || isSaving}
              onClick={() => setPending({ targets: { all: true }, require: true, count: data.members_total })}
            >
              Require for everyone
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={isSaving || data.members_required === 0}
              onClick={() => setPending({ targets: { all: true }, require: false, count: data.members_required })}
            >
              Stop for everyone
            </Button>
          </div>
        </div>
        <dl className="mt-4 grid grid-cols-3 gap-2 text-center">
          {[
            { label: "Members", value: data.members_total },
            { label: "Required", value: data.members_required },
            { label: "Authenticator set up", value: data.members_enrolled },
          ].map((item) => (
            <div key={item.label} className="rounded-lg border border-subtle bg-surface-1 px-2 py-2">
              <dd className="text-16 font-semibold text-primary tabular-nums">{item.value}</dd>
              <dt className="text-11 text-tertiary">{item.label}</dt>
            </div>
          ))}
        </dl>
        {(!data.available || !data.you_are_enrolled) && (
          <div className="mt-4 flex flex-col gap-3 rounded-lg border border-subtle bg-surface-1 p-3 sm:flex-row sm:items-center">
            <Smartphone className="h-4 w-4 flex-shrink-0 text-secondary" />
            <p className="flex-1 text-12 text-secondary">
              {!data.available
                ? "Two-factor authentication is switched off for this instance."
                : "To require it for yourself, set up an authenticator on your own account first, so you can't lock yourself out."}
            </p>
            {data.available && (
              <a href={setupHref} className={getButtonStyling("secondary", "sm")}>
                Set up my authenticator
              </a>
            )}
          </div>
        )}
      </div>

      {/* members */}
      <div className="rounded-xl border border-subtle bg-layer-1">
        <div className="flex flex-col gap-3 border-b border-subtle p-3 sm:flex-row sm:items-center sm:justify-between sm:p-4">
          <label className="relative flex w-full items-center sm:max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-placeholder" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search members"
              aria-label="Search members"
              className="w-full rounded-md border border-subtle bg-surface-1 py-1.5 pr-2 pl-8 text-13 text-primary outline-none placeholder:text-placeholder focus:border-strong"
            />
          </label>
          <div className="flex gap-1 rounded-md bg-layer-2 p-0.5" role="tablist" aria-label="Filter members">
            {FILTERS.map((option) => (
              <button
                key={option.key}
                type="button"
                role="tab"
                aria-selected={filter === option.key}
                onClick={() => setFilter(option.key)}
                className={cn("rounded px-2.5 py-1 text-12 text-secondary", {
                  "bg-surface-1 text-primary shadow-raised-100": filter === option.key,
                })}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>

        {/* bulk actions */}
        {selected.size > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-b border-subtle bg-accent-primary/5 px-3 py-2 sm:px-4">
            <span className="mr-auto text-12 font-medium text-primary">{selected.size} selected</span>
            <Button
              size="sm"
              disabled={!data.available || isSaving}
              onClick={() =>
                setPending({ targets: { member_ids: [...selected] }, require: true, count: selected.size })
              }
            >
              Require two-factor
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={isSaving}
              onClick={() =>
                setPending({ targets: { member_ids: [...selected] }, require: false, count: selected.size })
              }
            >
              Stop requiring
            </Button>
            <Button variant="link" size="sm" onClick={() => setSelected(new Set())}>
              Clear
            </Button>
          </div>
        )}

        <div className="flex items-center gap-3 border-b border-subtle px-3 py-2 text-11 font-medium text-tertiary uppercase sm:px-4">
          <Checkbox
            checked={allVisibleSelected}
            indeterminate={!allVisibleSelected && someVisibleSelected}
            onChange={toggleAllVisible}
            aria-label="Select all shown members"
            disabled={visibleIds.length === 0}
          />
          <span className="flex-1">Member</span>
          <span className="hidden w-36 sm:block">Authenticator</span>
          <span className="w-20 text-right">Required</span>
        </div>

        {visible.length === 0 ? (
          <p className="px-4 py-8 text-center text-13 text-tertiary">No members match.</p>
        ) : (
          <ul>
            {visible.map((member) => (
              <li
                key={member.id}
                className="flex items-center gap-3 border-b border-subtle px-3 py-2.5 last:border-b-0 sm:px-4"
              >
                <Checkbox
                  checked={selected.has(member.id)}
                  onChange={() => toggleSelected(member.id)}
                  aria-label={`Select ${member.display_name}`}
                />
                <div className="flex min-w-0 flex-1 items-center gap-2.5">
                  <Avatar name={member.display_name} src={getFileURL(member.avatar)} size="md" />
                  <div className="min-w-0">
                    <p className="truncate text-13 font-medium text-primary">
                      {member.full_name || member.display_name}
                    </p>
                    <p className="truncate text-11 text-tertiary">{member.email}</p>
                    <p className="mt-0.5 text-11 sm:hidden">
                      {member.enrolled ? (
                        <span className="text-[rgb(34,160,94)]">Authenticator set up</span>
                      ) : (
                        <span className="text-tertiary">Not set up yet</span>
                      )}
                    </p>
                  </div>
                </div>
                <span className="hidden w-36 text-12 sm:block">
                  {member.enrolled ? (
                    <span className="rounded-full bg-[rgba(34,160,94,0.15)] px-2 py-0.5 text-[rgb(34,160,94)]">
                      Set up
                    </span>
                  ) : (
                    <span className="rounded-full bg-layer-2 px-2 py-0.5 text-tertiary">Not set up yet</span>
                  )}
                </span>
                <span className="flex w-20 justify-end">
                  <ToggleSwitch
                    value={member.required}
                    onChange={() => void apply({ member_ids: [member.id] }, !member.required, member.id)}
                    disabled={savingIds.has(member.id) || (!member.required && !data.available)}
                    label={`${member.required ? "Stop requiring" : "Require"} two-factor sign-in for ${member.display_name}`}
                  />
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <p className="text-11 text-tertiary">
        Someone lost their phone? Reset their authenticator from Members; if two-factor is required for them, they set
        it up again at their next visit. Every change is recorded in the activity log.
      </p>

      <AlertModalCore
        isOpen={pending !== null}
        handleClose={() => setPending(null)}
        handleSubmit={() => pending && void apply(pending.targets, pending.require)}
        isSubmitting={isSaving}
        variant={pending?.require ? "primary" : "danger"}
        title={
          pending?.require
            ? `Require two-factor sign-in for ${"all" in (pending?.targets ?? {}) ? "everyone" : `${pending?.count} ${pending?.count === 1 ? "member" : "members"}`}?`
            : `Stop requiring two-factor sign-in for ${"all" in (pending?.targets ?? {}) ? "everyone" : `${pending?.count} ${pending?.count === 1 ? "member" : "members"}`}?`
        }
        primaryButtonText={{ default: pending?.require ? "Require it" : "Stop requiring it", loading: "Saving…" }}
        content={
          pending?.require
            ? "They'll need a code from an authenticator app each time they sign in. Anyone who hasn't set one up is asked to at their next visit; their open sessions are held until they do. This is recorded in the activity log."
            : "They'll sign in with just their password. Authenticators they set up are kept, ready if you require it again. This is recorded in the activity log."
        }
      />
    </div>
  );
}
