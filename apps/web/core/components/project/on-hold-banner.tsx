import { observer } from "mobx-react";
import Link from "next/link";
import { CirclePause } from "lucide-react";
// hooks
import { useProject } from "@/hooks/store/use-project";

/** Inside a project on hold: everything is read only until a project admin makes it active again */
export const ProjectOnHoldBanner = observer(function ProjectOnHoldBanner(props: {
  workspaceSlug: string;
  projectId: string;
}) {
  const { workspaceSlug, projectId } = props;
  const { getProjectById } = useProject();
  const project = getProjectById(projectId);
  if (project?.status !== "on_hold") return null;
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 border-b border-warning-subtle bg-warning-subtle px-4 py-2 text-13 text-warning-primary">
      <span className="flex items-center gap-1.5 font-medium">
        <CirclePause className="size-4" />
        This project is on hold: everything is read only.
      </span>
      <Link href={`/${workspaceSlug}/settings/projects/${projectId}`} className="underline underline-offset-2">
        Project settings
      </Link>
    </div>
  );
});
