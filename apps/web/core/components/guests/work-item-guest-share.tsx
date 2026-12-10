import { useState } from "react";
import useSWR from "swr";
import { Plus, X } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Avatar, CustomSelect } from "@plane/ui";
import { getFileURL } from "@plane/utils";
// services
import { GuestShareService } from "@/services/guest-share.service";

const service = new GuestShareService();

type Props = { workspaceSlug: string; projectId: string; issueId: string; disabled: boolean };

/** The project's guests (people from outside the company) this work item is shared with; only they see it. */
export function WorkItemGuestShare(props: Props) {
  const { workspaceSlug, projectId, issueId, disabled } = props;
  const { data, mutate } = useSWR(`WORK_ITEM_GUEST_SHARES_${issueId}`, () =>
    service.list(workspaceSlug, projectId, issueId)
  );
  const [busy, setBusy] = useState(false);

  const run = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try {
      await mutate((await action()) as typeof data, { revalidate: false });
      setToast({ type: TOAST_TYPE.SUCCESS, title: done });
    } catch (error) {
      const message = (error as { error?: string } | undefined)?.error ?? "Please try again.";
      setToast({ type: TOAST_TYPE.ERROR, title: "Not changed", message });
    } finally {
      setBusy(false);
    }
  };

  if (!data) return <span className="text-13 text-placeholder">…</span>;
  const sharedIds = new Set(data.shared.map((guest) => guest.id));
  const available = data.guests.filter((guest) => !sharedIds.has(guest.id));

  return (
    <div className="flex min-w-0 flex-wrap items-center gap-1.5 py-0.5">
      {data.shared.map((guest) => (
        <span
          key={guest.id}
          className="flex items-center gap-1 rounded border border-warning-strong bg-warning-subtle py-0.5 pr-1 pl-0.5 text-12 text-primary"
          title={guest.organization ? `Guest from ${guest.organization}` : "Guest"}
        >
          <Avatar size="sm" name={guest.display_name} src={getFileURL(guest.avatar_url ?? "")} />
          {guest.display_name}
          {!disabled && (
            <button
              type="button"
              aria-label={`Stop sharing with ${guest.display_name}`}
              disabled={busy}
              onClick={() =>
                void run(
                  () => service.unshare(workspaceSlug, projectId, issueId, guest.id),
                  `No longer shared with ${guest.display_name}`
                )
              }
              className="rounded text-tertiary hover:text-primary"
            >
              <X className="size-3" />
            </button>
          )}
        </span>
      ))}
      {data.guests.length === 0 ? (
        <span className="text-13 text-placeholder" title="Invite a guest in the project's Settings › Members">
          No guests in this project
        </span>
      ) : (
        !disabled &&
        available.length > 0 && (
          <CustomSelect
            value={null}
            disabled={busy}
            onChange={(guestId: string) => {
              const guest = available.find((row) => row.id === guestId);
              void run(
                () => service.share(workspaceSlug, projectId, issueId, guestId),
                `Shared with ${guest?.display_name ?? "the guest"}`
              );
            }}
            customButton={
              <span className="flex items-center gap-1 rounded border border-subtle px-1.5 py-0.5 text-12 text-secondary hover:bg-layer-1">
                <Plus className="size-3" /> Share with a guest
              </span>
            }
            noChevron
          >
            {available.map((guest) => (
              <CustomSelect.Option key={guest.id} value={guest.id}>
                <span className="flex items-center gap-2">
                  {guest.display_name}
                  {guest.organization && <span className="text-11 text-tertiary">{guest.organization}</span>}
                </span>
              </CustomSelect.Option>
            ))}
          </CustomSelect>
        )
      )}
      {data.shared.length === 0 && (disabled || available.length === 0) && data.guests.length > 0 && (
        <span className="text-13 text-placeholder">Not shared</span>
      )}
    </div>
  );
}
