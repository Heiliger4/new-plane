import { useState } from "react";
import { observer } from "mobx-react";
import { X } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TPlanDeliverableDetail } from "@plane/types";
import { TextArea } from "@plane/ui";
// hooks
import { useUser } from "@/hooks/store/user";
// local imports
import { getPlanErrorMessage, planService, shortDate, useMemberName } from "../helpers";

type Props = {
  workspaceSlug: string;
  projectId: string;
  deliverable: TPlanDeliverableDetail;
  onChange: () => void;
};

/** The deliverable's dated updates; the latest shows in the plan's table and the weekly update. */
export const DeliverableRemarks = observer(function DeliverableRemarks(props: Props) {
  const { workspaceSlug, projectId, deliverable, onChange } = props;
  const { data: currentUser } = useUser();
  const memberName = useMemberName();
  const [text, setText] = useState("");
  const [posting, setPosting] = useState(false);

  const run = async (action: () => Promise<unknown>) => {
    try {
      await action();
      onChange();
      return true;
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getPlanErrorMessage(error) });
      return false;
    }
  };

  const post = async () => {
    if (!text.trim()) return;
    setPosting(true);
    if (await run(() => planService.createRemark(workspaceSlug, projectId, deliverable.id, text.trim()))) setText("");
    setPosting(false);
  };

  return (
    <section className="space-y-2">
      <h3 className="text-14 font-medium text-primary">Updates</h3>
      {deliverable.can_keep && (
        <div className="flex items-start gap-2">
          <TextArea
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="Where does it stand?"
            className="min-h-12 flex-grow text-13"
          />
          <Button variant="primary" size="sm" loading={posting} disabled={!text.trim()} onClick={() => void post()}>
            Post
          </Button>
        </div>
      )}
      <div className="space-y-2">
        {deliverable.remarks.map((remark) => (
          <div key={remark.id} className="group flex items-start gap-3 text-13">
            <span className="w-14 flex-shrink-0 text-12 text-tertiary">{shortDate(remark.created_at)}</span>
            <div className="flex-grow">
              <span className="text-12 font-medium text-secondary">{memberName(remark.created_by) || "System"}</span>
              <p className="whitespace-pre-line text-primary">{remark.text}</p>
            </div>
            {(deliverable.can_edit || remark.created_by === currentUser?.id) && (
              <button
                type="button"
                className="hidden h-6 w-6 place-items-center rounded text-tertiary group-hover:grid hover:bg-layer-1 hover:text-danger-primary"
                onClick={() =>
                  void run(() => planService.deleteRemark(workspaceSlug, projectId, deliverable.id, remark.id))
                }
                aria-label="Delete update"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        ))}
        {deliverable.remarks.length === 0 && <div className="text-12 text-tertiary">No updates yet.</div>}
      </div>
    </section>
  );
});
