import useSWR from "swr";
import Link from "next/link";
// plane imports
import { GOD_MODE_URL } from "@plane/constants";
import { Loader } from "@plane/ui";
// services
import { UserService } from "@/services/user.service";

const userService = new UserService();

const Chip = ({ children, title }: { children: React.ReactNode; title?: string }) => (
  <span title={title} className="rounded-full border border-subtle bg-layer-2 px-2.5 py-0.5 text-12 text-primary">
    {children}
  </span>
);

/**
 * Where you belong: in each workspace, your role, the projects you're in (and your role there), your teams and the
 * project teamspaces you lead, direct or are a member of. Only your own.
 */
export function ProfileMemberships() {
  const { data, error } = useSWR("MY_TEAMSPACES", () => userService.getMyTeamspaces(), { revalidateOnFocus: false });
  // the instance-wide role, above any workspace: the Super Admin runs the whole installation
  const { data: instanceAdmin } = useSWR("INSTANCE_ADMIN_STATUS", () => userService.currentUserInstanceAdminStatus(), {
    revalidateOnFocus: false,
  });

  return (
    <section className="flex flex-col gap-4">
      <div>
        <h3 className="text-14 font-semibold text-primary">Where you belong</h3>
        <p className="text-12 text-tertiary">
          Your role, your workspaces, the projects you&apos;re in and the teamspaces you belong to.
        </p>
      </div>
      {instanceAdmin?.is_instance_admin && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-subtle p-4">
          <div className="flex flex-col gap-0.5">
            <span className="text-14 font-medium text-primary">This installation</span>
            <span className="text-12 text-tertiary">
              You run the whole installation and can enter any workspace from{" "}
              <a href={GOD_MODE_URL} className="text-accent-primary hover:underline">
                Super Admin
              </a>
              .
            </span>
          </div>
          <span className="rounded-full bg-accent-subtle px-2.5 py-0.5 text-12 font-medium text-accent-primary">
            Super Admin
          </span>
        </div>
      )}
      {error ? (
        <p className="text-13 text-danger-primary">This could not be loaded. Please try again.</p>
      ) : !data ? (
        <Loader className="space-y-3">
          <Loader.Item height="90px" />
        </Loader>
      ) : data.workspaces.length === 0 ? (
        <p className="text-13 text-tertiary">You are not in any workspace yet.</p>
      ) : (
        data.workspaces.map((workspace) => (
          <div key={workspace.slug} className="flex flex-col gap-3 rounded-lg border border-subtle p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-14 font-medium text-primary">{workspace.name}</span>
              <span className="rounded-full bg-accent-subtle px-2.5 py-0.5 text-12 font-medium text-accent-primary">
                {workspace.role_name && workspace.role_name !== workspace.role
                  ? `${workspace.role_name} (${workspace.role})`
                  : workspace.role}
              </span>
            </div>

            <div className="flex flex-col gap-1.5">
              <span className="text-11 font-medium tracking-wide text-tertiary uppercase">Projects</span>
              <div className="flex flex-wrap gap-1.5">
                {workspace.projects.length === 0 ? (
                  <span className="text-12 text-tertiary">Not in any project yet</span>
                ) : (
                  workspace.projects.map((project) => (
                    <Link key={project.id} href={`/${workspace.slug}/projects/${project.id}/issues`}>
                      <Chip title={`Your role: ${project.role}${project.is_lead ? ", project lead" : ""}`}>
                        {project.name}
                        <span className="ml-1.5 text-tertiary">· {project.is_lead ? "Lead" : project.role}</span>
                      </Chip>
                    </Link>
                  ))
                )}
              </div>
            </div>

            <div className="flex flex-col gap-1.5">
              <span className="text-11 font-medium tracking-wide text-tertiary uppercase">Teamspaces</span>
              <div className="flex flex-wrap gap-1.5">
                {workspace.global_teams.length === 0 && workspace.teamspaces.length === 0 ? (
                  <span className="text-12 text-tertiary">Not in a teamspace yet</span>
                ) : (
                  <>
                    {workspace.global_teams.map((team) => (
                      <Chip key={team.id} title={`Scored with the ${team.kpi_template}`}>
                        {team.name}
                      </Chip>
                    ))}
                    {workspace.teamspaces.map((teamspace) => (
                      <Chip key={teamspace.id} title={`${teamspace.project.name}: ${teamspace.your_roles.join(", ")}`}>
                        {teamspace.name}
                        <span className="ml-1.5 text-tertiary">
                          · {teamspace.project.identifier} · {teamspace.your_roles.join(", ")}
                        </span>
                      </Chip>
                    ))}
                  </>
                )}
              </div>
            </div>
          </div>
        ))
      )}
    </section>
  );
}
