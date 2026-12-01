import { orderBy } from "lodash-es";
import { Inbox } from "lucide-react";
// plane imports
import { renderFormattedDate } from "@plane/utils";
// services
import type { TPortfolioOverview } from "@/services/executive-dashboard.service";
// local
import type { TPortfolioActions } from "./types";
import { Dot, GROUP, GROUP_ORDER, Ring, SplitBar, percent, plural } from "./shared";

/** "7 of 12 active projects need attention", the project strip and its legend, and what waits on the person. */
export function SummaryHeadline(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const { data, actions } = props;
  const { counts, overdue, on_hold: onHold, waiting } = data;
  const attention = counts.off_track + counts.at_risk;
  const headline =
    counts.active === 0
      ? "No project has work under way"
      : attention === 0
        ? `All ${plural(counts.active, "active project")} are on track`
        : `${attention} of ${plural(counts.active, "active project")} need${attention === 1 ? "s" : ""} attention`;
  // one square per project, worst first
  const strip = GROUP_ORDER.flatMap((group) => Array.from({ length: counts[group] }, () => group));
  const waitingParts = [
    waiting.approvals > 0 && plural(waiting.approvals, "approval"),
    waiting.invites > 0 && plural(waiting.invites, "workspace invite"),
  ].filter(Boolean);

  return (
    <div className="flex flex-col gap-8 lg:flex-row lg:items-start lg:justify-between">
      <div className="min-w-0">
        <h1 className="text-[32px] leading-tight font-semibold tracking-tight sm:text-[40px]">{headline}</h1>
        <p className="pd-muted text-15 mt-3">
          {plural(overdue.total, "work item")} {overdue.total === 1 ? "is" : "are"} overdue and {onHold.total}{" "}
          {onHold.total === 1 ? "is" : "are"} on hold. {counts.not_started} of {plural(counts.total, "project")}{" "}
          {counts.not_started === 1 ? "hasn't" : "haven't"} started yet. Updated {renderFormattedDate(data.updated_at)}.
        </p>
        {strip.length > 0 && (
          <div className="mt-6 flex flex-wrap gap-[3px]" aria-hidden="true">
            {strip.map((group, index) => (
              <span
                // oxlint-disable-next-line react/no-array-index-key
                key={index}
                className="h-6 w-6 rounded-[4px]"
                style={{ backgroundColor: GROUP[group].color }}
              />
            ))}
          </div>
        )}
        <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-13">
          {GROUP_ORDER.map((group) => (
            <span key={group} className="flex items-center gap-2">
              <Dot color={GROUP[group].color} size={7} />
              <span className="font-semibold">{counts[group]}</span>
              <span className="pd-muted">{GROUP[group].label.toLowerCase()}</span>
            </span>
          ))}
        </div>
      </div>

      <div className="pd-card w-full flex-shrink-0 p-6 lg:w-[336px]">
        <div className="flex items-center gap-4">
          <span className="pd-icon-tile">
            <Inbox className="pd-muted size-5" />
          </span>
          <div className="min-w-0">
            <p className="text-15 font-medium">Waiting on you</p>
            <p className="pd-muted text-13">{waitingParts.length ? waitingParts.join(", ") : "Nothing right now"}</p>
          </div>
        </div>
        {waiting.approvals > 0 ? (
          <button
            type="button"
            onClick={actions.openApprovals}
            className="pd-brand-button mt-5 h-10 w-full rounded-full text-14 font-medium"
          >
            Review {waiting.approvals === 1 ? "approval" : "approvals"}
          </button>
        ) : waiting.invites > 0 ? (
          <button
            type="button"
            onClick={actions.openInvites}
            className="pd-brand-button mt-5 h-10 w-full rounded-full text-14 font-medium"
          >
            Review invites
          </button>
        ) : null}
      </div>
    </div>
  );
}

function Counter(props: { label: string; value: string; bar: React.ReactNode; caption: string; onClick?: () => void }) {
  const { label, value, bar, caption, onClick } = props;
  const body = (
    <>
      <p className="pd-muted text-14">{label}</p>
      <p className="mt-4 text-[40px] leading-none font-semibold tracking-tight">{value}</p>
      <div className="mt-5">{bar}</div>
      <p className="pd-muted mt-3 text-12">{caption}</p>
    </>
  );
  return onClick ? (
    <button
      type="button"
      onClick={onClick}
      className="pd-card p-6 text-left transition-transform hover:-translate-y-0.5"
    >
      {body}
    </button>
  ) : (
    <div className="pd-card p-6">{body}</div>
  );
}

/** Delivered, Overdue, On hold and Contributing now. */
export function SummaryCounters(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const { data, actions } = props;
  const { work, overdue, on_hold: onHold, people } = data;
  const delivered = percent(work.completed, work.total);
  const { under_week: underWeek, weeks, over_month: overMonth } = overdue.buckets;
  const thirdParty = onHold.counts.third_party_on_hold;
  const parked = onHold.counts.parked;
  const internal = onHold.counts.internal_on_hold;
  const overdueCaption =
    overdue.total === 0
      ? "Nothing is late"
      : underWeek * 2 >= overdue.total
        ? `${underWeek >= overdue.total ? "All" : underWeek * 2 === overdue.total ? "Half" : "Most"} are less than a week late`
        : `${overMonth} over a month late`;
  const holdParts = [
    thirdParty > 0 && `${thirdParty} waiting on partners`,
    parked > 0 && `${parked} parked`,
    internal > 0 && `${internal} internal`,
  ].filter(Boolean);

  return (
    <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 xl:grid-cols-4">
      <Counter
        label="Delivered"
        value={`${delivered}%`}
        bar={<SplitBar parts={[{ value: work.completed, color: "var(--pd-brand)" }]} total={work.total} />}
        caption={`${work.completed} of ${plural(work.total, "work item")}`}
        onClick={actions.openProjects}
      />
      <Counter
        label="Overdue"
        value={`${overdue.total}`}
        bar={
          <SplitBar
            parts={[
              { value: underWeek, color: "var(--pd-age-1)" },
              { value: weeks, color: "var(--pd-age-2)" },
              { value: overMonth, color: "var(--pd-age-3)" },
            ]}
            total={overdue.total}
          />
        }
        caption={overdueCaption}
        onClick={actions.openOverdue}
      />
      <Counter
        label="On hold"
        value={`${onHold.total}`}
        bar={
          <SplitBar
            parts={[
              { value: thirdParty, color: "var(--pd-gold)" },
              { value: parked, color: "var(--pd-grey)" },
              { value: internal, color: "var(--pd-ink)" },
            ]}
            total={onHold.total}
          />
        }
        caption={holdParts.length ? holdParts.join(", ") : "Nothing is paused"}
        onClick={actions.openOnHold}
      />
      <Counter
        label="Contributing now"
        value={`${people.contributing}`}
        bar={<SplitBar parts={[{ value: people.contributing, color: "var(--pd-gold)" }]} total={people.total} />}
        caption={`${percent(people.contributing, people.total)}% of ${plural(people.total, "employee")}`}
        onClick={actions.openPeople}
      />
    </div>
  );
}

/** Off track, at risk and on track, each a column of its projects with how much each has delivered. */
export function PortfolioHealth(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const { data, actions } = props;
  const { counts } = data;
  const columns = (["off_track", "at_risk", "on_track"] as const).map((group) => ({
    group,
    // the most overdue first, then the most delivered
    projects: orderBy(
      data.projects.filter((project) => project.group === group),
      [(project) => project.overdue, (project) => project.completion ?? 0],
      ["desc", "desc"]
    ),
  }));
  const SHOWN = 5;

  return (
    <section className="pd-card p-6" style={{ background: "var(--pd-panel)" }}>
      <div className="mb-6 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="text-15 font-medium">Portfolio health</h2>
        <p className="pd-faint text-13">{plural(counts.active, "active project")}, grouped by overdue work</p>
      </div>
      <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
        {columns.map(({ group, projects }) => (
          <div key={group} className="flex flex-col rounded-[20px] p-4" style={{ background: "var(--pd-column)" }}>
            <div className="flex items-center justify-between">
              <span className="text-15 flex items-center gap-2 font-medium">
                <Dot color={GROUP[group].color} size={7} />
                {GROUP[group].label}
              </span>
              <span className="text-24 font-semibold">{projects.length}</span>
            </div>
            <p className="pd-faint mt-1 mb-4 text-12">{GROUP[group].hint}</p>
            <div className="flex flex-col gap-2">
              {projects.slice(0, SHOWN).map((project) => (
                <button
                  key={project.id}
                  type="button"
                  onClick={() => actions.openProject(project.id)}
                  className="flex items-center gap-4 rounded-xl px-4 py-3.5 text-left transition-colors hover:opacity-90"
                  style={{ background: "var(--pd-row)" }}
                >
                  <Ring value={project.completion} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-14 font-medium">{project.name}</span>
                    <span className="pd-muted block text-12">
                      {percent(project.completed, project.total)}% delivered,{" "}
                      {plural(project.people, "person", "people")}
                    </span>
                  </span>
                  {project.overdue > 0 ? (
                    <span className="text-15 flex items-center gap-2 font-semibold">
                      <Dot color="var(--pd-off)" size={7} />
                      {project.overdue}
                    </span>
                  ) : (
                    <span className="pd-faint text-12 whitespace-nowrap">
                      {project.completed} of {project.total}
                    </span>
                  )}
                </button>
              ))}
              {projects.length > SHOWN && (
                <p className="pd-faint px-4 pt-2 text-12">
                  {plural(projects.length - SHOWN, "more project")}
                  {group === "on_track" ? ", no overdue items" : ""}
                </p>
              )}
              {projects.length === 0 && <p className="pd-faint px-1 text-12">None</p>}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-6 flex flex-wrap items-center justify-between gap-2 text-13">
        <p className="pd-muted">
          Not shown: {plural(counts.not_started, "project")} not started, {counts.completed} completed. The ring shows
          how much of each project is delivered.
        </p>
        <button type="button" onClick={actions.openProjects} className="pd-link font-medium hover:underline">
          View all {plural(counts.total, "project")}
        </button>
      </div>
    </section>
  );
}
