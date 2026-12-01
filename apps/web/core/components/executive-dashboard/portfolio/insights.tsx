import { orderBy } from "lodash-es";
import type { ReactNode } from "react";
import { BarChart3, UserRound, Users } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// services
import type { TPortfolioOverview } from "@/services/executive-dashboard.service";
// local
import type { TPortfolioActions } from "./types";
import { activeProjects, percent, plural } from "./shared";

function InsightCard(props: {
  icon: LucideIcon;
  title: string;
  children: ReactNode;
  action?: { label: string; onClick: () => void };
}) {
  const { icon: Icon, title, children, action } = props;
  return (
    <section className="pd-card flex h-full min-w-0 flex-col p-6">
      <span className="pd-icon-tile">
        <Icon className="pd-muted size-4" />
      </span>
      <h3 className="text-15 mt-6 leading-6 font-medium">{title}</h3>
      <div className="mt-4 flex-1">{children}</div>
      {action && (
        <button
          type="button"
          onClick={action.onClick}
          className="pd-link mt-6 w-fit text-14 font-medium hover:underline"
        >
          {action.label}
        </button>
      )}
    </section>
  );
}

const ORDINAL = ["largest", "second-largest", "third-largest"];

/** Three findings worth a look: where the late work is, a big team that hasn't delivered, and how many lead. */
export function Highlights(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const { data, actions } = props;
  const { projects, overdue, people } = data;

  // 1. the project holding the most overdue work
  const late = orderBy(projects, [(project) => project.overdue], ["desc"])[0];
  const lateShare = late && overdue.total > 0 ? percent(late.overdue, overdue.total) : 0;
  const squares = Math.min(20, overdue.total);
  const lateSquares = overdue.total > 0 && late ? Math.round((late.overdue / overdue.total) * squares) : 0;

  // 2. a big team with the least delivered: the biggest active project at the lowest delivery
  const bySize = orderBy(activeProjects(projects), [(project) => project.people], ["desc"]);
  const staffed = orderBy(bySize.slice(0, 3), [(project) => project.completion ?? 0], ["asc"])[0];
  const staffedRank = staffed ? bySize.indexOf(staffed) : -1;
  const staffedDelivered = staffed ? percent(staffed.completed, staffed.total) : 0;

  // 3. how many lead, teamspace by teamspace
  const leads = people.team_leads;
  const teams = data.teamspaces ?? [];
  const shownTeams = teams.slice(0, 5);
  const teamMax = Math.max(...shownTeams.map((team) => team.people), 1);
  const leaderless = teams.filter((team) => team.leads === 0 && team.people > 0).length;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <InsightCard
        icon={BarChart3}
        title={
          late && late.overdue > 0
            ? `${late.name} holds ${lateShare}% of all overdue work`
            : "No project has overdue work"
        }
        action={
          late && late.overdue > 0
            ? { label: `Open ${late.name}`, onClick: () => actions.openProject(late.id) }
            : undefined
        }
      >
        {late && late.overdue > 0 ? (
          <>
            <div className="grid w-fit grid-cols-10 gap-1.5" aria-hidden="true">
              {Array.from({ length: squares }, (_, index) => (
                <span
                  // oxlint-disable-next-line react/no-array-index-key
                  key={index}
                  className="h-4 w-4 rounded-[4px]"
                  style={{ backgroundColor: index < lateSquares ? "var(--pd-off)" : "var(--pd-track)" }}
                />
              ))}
            </div>
            <p className="pd-muted mt-4 text-14 leading-6">
              {late.overdue} of {plural(overdue.total, "overdue item")}, and {late.open} of its{" "}
              {plural(late.total, "work item")} {late.open === 1 ? "is" : "are"} still open.
            </p>
          </>
        ) : (
          <p className="pd-muted text-14 leading-6">Every work item with a due date is on time.</p>
        )}
      </InsightCard>

      <InsightCard
        icon={Users}
        title={
          staffed
            ? staffedDelivered === 0
              ? `${staffed.name} is fully staffed but hasn't delivered yet`
              : `${staffed.name} has a big team and ${staffedDelivered}% delivered`
            : "No team is at work yet"
        }
        action={staffed ? { label: `Open ${staffed.name}`, onClick: () => actions.openProject(staffed.id) } : undefined}
      >
        {staffed ? (
          <>
            <div className="flex gap-8">
              {[
                { value: `${staffed.people}`, label: "people" },
                { value: `${staffedDelivered}%`, label: "delivered" },
                { value: `${staffed.overdue}`, label: "overdue" },
              ].map((figure) => (
                <div key={figure.label}>
                  <p className="text-[28px] leading-8 font-semibold">{figure.value}</p>
                  <p className="pd-faint text-12">{figure.label}</p>
                </div>
              ))}
            </div>
            <p className="pd-muted mt-4 text-14 leading-6">
              The {ORDINAL[staffedRank] ?? "a large"} team in the portfolio
              {staffedDelivered === 0 ? ", with nothing shipped so far." : "."}
            </p>
          </>
        ) : null}
      </InsightCard>

      <InsightCard
        icon={UserRound}
        title={`${plural(leads, "team lead")} across ${plural(teams.length, "teamspace")}`}
        action={{ label: "View people", onClick: actions.openPeople }}
      >
        {/* each teamspace's people, with how many of them lead */}
        <div className="space-y-2 text-12">
          {shownTeams.map((team) => (
            <div key={team.id} className="flex items-center gap-3">
              <span className="pd-muted w-24 flex-shrink-0 truncate" title={team.name}>
                {team.name}
              </span>
              <span className="h-1.5 flex-1">
                <span
                  className="block h-full rounded-full"
                  style={{
                    width: `${Math.max(2, (team.people / teamMax) * 100)}%`,
                    backgroundColor: team.leads > 0 ? "var(--pd-ink)" : "var(--pd-brand)",
                  }}
                />
              </span>
              <span className="pd-faint w-20 flex-shrink-0 text-right whitespace-nowrap">
                {team.people} · {plural(team.leads, "lead")}
              </span>
            </div>
          ))}
          {teams.length > shownTeams.length && (
            <p className="pd-faint">and {plural(teams.length - shownTeams.length, "more teamspace")}</p>
          )}
        </div>
        <p className="pd-muted mt-4 text-14 leading-6">
          {teams.length === 0
            ? "No teamspace yet. "
            : leaderless > 0
              ? `${plural(leaderless, "teamspace")} ${leaderless === 1 ? "has" : "have"} no lead. `
              : "Every teamspace has a lead. "}
          Directors ({people.directors}) and chiefs ({people.ctos}) carry the rest.
        </p>
      </InsightCard>
    </div>
  );
}
