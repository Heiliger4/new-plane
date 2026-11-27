import { useState } from "react";
import { observer } from "mobx-react";
import { CirclePause, CirclePlay } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TProject } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { OnOffSwitch } from "@/components/common/on-off-switch";
// hooks
import { useProject } from "@/hooks/store/use-project";

/** Project settings: put the project on hold (or back to active); the Projects page groups by it */
export const ProjectStatusSetting = observer(function ProjectStatusSetting(props: {
  workspaceSlug: string;
  project: TProject;
  isAdmin: boolean;
}) {
  const { workspaceSlug, project, isAdmin } = props;
  const { updateProject } = useProject();
  const [saving, setSaving] = useState(false);
  const onHold = project.status === "on_hold";

  const toggle = async () => {
    setSaving(true);
    try {
      await updateProject(workspaceSlug, project.id, { status: onHold ? "active" : "on_hold" });
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: onHold ? "Active again" : "On hold",
        message: onHold ? `${project.name} is active.` : `${project.name} is on hold.`,
      });
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: "The status couldn't be changed." });
    } finally {
      setSaving(false);
    }
  };

  const Icon = onHold ? CirclePause : CirclePlay;
  return (
    <section className="mt-6 flex items-center justify-between gap-4 rounded-xl border border-subtle bg-surface-1 px-5 py-4">
      <span className="flex items-center gap-3">
        <span
          className={cn("grid size-9 place-items-center rounded-lg", {
            "bg-warning-subtle text-warning-primary": onHold,
            "bg-success-subtle text-success-primary": !onHold,
          })}
        >
          <Icon className="size-4" />
        </span>
        <span>
          <span className="flex items-center gap-2 text-14 font-medium text-primary">
            Project status
            <span
              className={cn("rounded-full px-2 py-0.5 text-11 font-medium", {
                "bg-warning-subtle text-warning-primary": onHold,
                "bg-success-subtle text-success-primary": !onHold,
              })}
            >
              {onHold ? "On hold" : "Active"}
            </span>
          </span>
          <span className="block text-12 text-tertiary">On hold groups it apart on the Projects page</span>
        </span>
      </span>
      <span className="flex items-center gap-2 text-12 text-secondary">
        On hold
        <OnOffSwitch
          state={onHold ? "on" : "off"}
          label="Project on hold"
          disabled={!isAdmin || saving}
          onToggle={() => void toggle()}
        />
      </span>
    </section>
  );
});
