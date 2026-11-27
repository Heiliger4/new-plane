import { useContext } from "react";
import { observer } from "mobx-react";
import { CalendarClock, ChevronRight } from "lucide-react";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";
// components
import { InboxPanelContext } from "@/components/workspace-notifications/panel-context";
// local
import { useApprovalsSummary } from "./use-approvals";

/** At the top of the notifications: the delay cases waiting on the person (and their own to justify) */
export const InboxApprovalsCard = observer(function InboxApprovalsCard(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data } = useApprovalsSummary(workspaceSlug);
  const router = useAppRouter();
  const panel = useContext(InboxPanelContext);
  const waiting = data?.waiting_on_me ?? 0;
  const toJustify = data?.to_justify ?? 0;
  if (!data?.show || waiting + toJustify === 0) return null;

  const open = (tab: "waiting" | "mine") => {
    router.push(`/${workspaceSlug}/approvals?tab=${tab}`);
    panel?.close();
  };

  return (
    <div className="flex flex-col gap-1.5 border-b border-subtle px-3 py-2.5">
      {[
        {
          tab: "waiting" as const,
          count: waiting,
          text: waiting === 1 ? "delay case waits on you" : "delay cases wait on you",
        },
        {
          tab: "mine" as const,
          count: toJustify,
          text: toJustify === 1 ? "missed deadline to justify" : "missed deadlines to justify",
        },
      ]
        .filter((row) => row.count > 0)
        .map((row) => (
          <button
            key={row.tab}
            type="button"
            onClick={() => open(row.tab)}
            className="flex w-full items-center gap-2.5 rounded-lg border border-danger-subtle bg-danger-subtle/50 px-3 py-2 text-left transition-colors hover:bg-danger-subtle"
          >
            <span className="grid size-7 flex-shrink-0 place-items-center rounded-md bg-danger-primary text-white">
              <CalendarClock className="size-3.5" />
            </span>
            <span className="min-w-0 flex-1 text-13 text-primary">
              <span className="font-semibold">{row.count}</span> {row.text}
            </span>
            <span className="rounded-full bg-danger-primary px-1.5 text-10 leading-4 font-semibold text-white">
              {row.count}
            </span>
            <ChevronRight className="size-3.5 text-tertiary" />
          </button>
        ))}
    </div>
  );
});
