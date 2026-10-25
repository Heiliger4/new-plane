import type { ReactNode } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Lock } from "lucide-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useUserPermissions } from "@/hooks/store/user";

/**
 * Archives are for admins: workspace admins everywhere, and a project's admins in that project. Everyone else sees
 * a short note instead (the links to archives are hidden from them too).
 */
export const ArchivesAdminOnly = observer(function ArchivesAdminOnly({ children }: { children: ReactNode }) {
  const { workspaceSlug, projectId } = useParams();
  const { allowPermissions } = useUserPermissions();
  const slug = workspaceSlug?.toString() ?? "";
  const isWorkspaceAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, slug);
  const isProjectAdmin =
    !!projectId &&
    allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, slug, projectId.toString());

  if (isWorkspaceAdmin || isProjectAdmin) return <>{children}</>;
  return (
    <div className="grid h-full w-full place-items-center p-6">
      <div className="max-w-sm text-center">
        <span className="mx-auto mb-3 grid size-10 place-items-center rounded-full bg-layer-2 text-tertiary">
          <Lock className="size-4" />
        </span>
        <h2 className="text-14 font-medium text-primary">Archives are for admins</h2>
        <p className="mt-1 text-13 text-secondary">Ask a workspace or project admin if you need something archived.</p>
        <Link href={`/${slug}/`} className="mt-4 inline-block text-13 font-medium text-accent-primary hover:underline">
          Back to home
        </Link>
      </div>
    </div>
  );
});
