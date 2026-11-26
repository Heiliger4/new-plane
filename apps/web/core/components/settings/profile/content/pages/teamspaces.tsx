import useSWR from "swr";
import { Crown, Eye, UsersRound } from "lucide-react";
// plane imports
import { Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { ProfileSettingsHeading } from "@/components/settings/profile/heading";
import Link from "next/link";
// services
import { UserService } from "@/services/user.service";
import { workItemAccessLabel } from "@/components/project-teamspaces/global/work-item-access";

const userService = new UserService();

const ROLE_STYLES = {
  lead: { label: "Lead", icon: Crown, className: "border-warning-subtle bg-warning-subtle text-warning-primary" },
  director: { label: "Director", icon: Eye, className: "border-accent-subtle bg-accent-subtle text-accent-primary" },
  member: { label: "Member", icon: UsersRound, className: "border-subtle bg-layer-2 text-secondary" },
} as const;

export function TeamspacesProfileSettings() {
  const { data, error } = useSWR("MY_TEAMSPACES", () => userService.getMyTeamspaces(), { revalidateOnFocus: false });

  return (
    <div className="size-full">
      <ProfileSettingsHeading
        title="Teamspaces"
        description="The teams you belong to in each workspace, and your part in each project teamspace. Your team decides the KPI template you are scored with."
      />
      <div className="mt-7 flex flex-col gap-8">
        {error ? (
          <p className="text-13 text-danger-primary">Your teamspaces could not be loaded. Please try again.</p>
        ) : !data ? (
          <Loader className="space-y-3">
            <Loader.Item height="60px" />
            <Loader.Item height="120px" />
          </Loader>
        ) : data.workspaces.length === 0 ? (
          <p className="text-13 text-tertiary">You are not in any workspace yet.</p>
        ) : (
          data.workspaces.map((workspace) => (
            <section key={workspace.slug} className="flex flex-col gap-3">
              <h3 className="text-14 font-semibold text-primary">{workspace.name}</h3>

              <div className="flex flex-wrap items-center gap-2">
                <span className="text-12 text-tertiary">Your teams:</span>
                {workspace.global_teams.length === 0 ? (
                  <span className="text-12 text-tertiary">none yet — ask a workspace admin to add you to one</span>
                ) : (
                  workspace.global_teams.map((team) => (
                    <span
                      key={team.id}
                      title={`Scored with the ${team.kpi_template} · work items: ${workItemAccessLabel(team).toLowerCase()}${team.can_decide_intake ? " · decides intake" : ""}`}
                      className="rounded-full border border-subtle bg-layer-2 px-2.5 py-1 text-12 text-primary"
                    >
                      {team.name}
                      <span className="ml-1.5 text-tertiary">· {team.kpi_template}</span>
                    </span>
                  ))
                )}
              </div>

              {workspace.teamspaces.length === 0 ? (
                <p className="rounded-md border border-subtle px-4 py-3 text-13 text-tertiary">
                  You are not in a project teamspace in this workspace.
                </p>
              ) : (
                <div className="divide-y divide-subtle overflow-hidden rounded-md border border-subtle">
                  {workspace.teamspaces.map((teamspace) => (
                    <div key={teamspace.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                      <div className="flex min-w-0 flex-col gap-0.5">
                        <Link
                          href={`/${workspace.slug}/projects/${teamspace.project.id}/teamspaces`}
                          className="truncate text-13 font-medium text-primary hover:underline"
                        >
                          {teamspace.name}
                        </Link>
                        <span className="truncate text-12 text-tertiary">
                          {teamspace.project.name} ({teamspace.project.identifier}) · {teamspace.member_count}{" "}
                          {teamspace.member_count === 1 ? "member" : "members"}
                          {teamspace.leads.length > 0
                            ? ` · led by ${teamspace.leads.map((lead) => lead.display_name).join(", ")}`
                            : " · no lead yet"}
                          {teamspace.directors.length > 0
                            ? ` · ${teamspace.directors.length === 1 ? "director" : "directors"} ${teamspace.directors
                                .map((director) => director.display_name)
                                .join(", ")}`
                            : ""}
                        </span>
                      </div>
                      <div className="flex flex-shrink-0 gap-1.5">
                        {teamspace.your_roles.map((role) => {
                          const style = ROLE_STYLES[role];
                          const Icon = style.icon;
                          return (
                            <span
                              key={role}
                              className={cn(
                                "flex items-center gap-1 rounded-full border px-2 py-0.5 text-11 font-medium",
                                style.className
                              )}
                            >
                              <Icon className="size-3" />
                              {style.label}
                            </span>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          ))
        )}
      </div>
    </div>
  );
}
