import { observer } from "mobx-react";
import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";
import { ArrowLeft, Bug } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { Loader } from "@plane/ui";
// hooks
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaEmpty } from "./common";
import { qaPath } from "./constants";
import { DefectDetail } from "./defects";
import { QaBugStatusControl } from "./bug-status";
import { useQaResultValues } from "./result-values";
import { qaKeys, useQaMembers, useQaPermissions, useQaSettings } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string; runId: string; caseId: string };

/** Project → QA → Defects → one failed case, on its own page: the case, what happened, evidence and its bug. */
export const QaDefectPage = observer(function QaDefectPage(props: Props) {
  const { workspaceSlug, projectId, runId, caseId } = props;
  const { mutate: globalMutate } = useSWRConfig();
  const { canEdit } = useQaPermissions(workspaceSlug, projectId, "issues");
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const { data: settings } = useQaSettings(workspaceSlug, projectId);
  const key = `QA_RESULT_${runId}_${caseId}`;
  const {
    data: result,
    error,
    mutate,
  } = useSWR(key, () => qaService.getResult(workspaceSlug, projectId, runId, caseId));
  // the bug's workflow: which statuses this person may move it to
  const bugId = result?.bug?.id;
  const { data: bugDetail, mutate: mutateBug } = useSWR(bugId ? `QA_BUG_${bugId}` : null, () =>
    qaService.getBug(workspaceSlug, projectId, bugId!)
  );
  const { isFailed } = useQaResultValues(workspaceSlug);

  if (error)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="This case is not in the test run">
          <Link className="text-accent-primary" href={qaPath(workspaceSlug, projectId, "defects")}>
            Back to Defects
          </Link>
        </QaEmpty>
      </div>
    );
  if (!result)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="60px" />
        <Loader.Item height="320px" />
      </Loader>
    );

  const bugHref = result.bug ? qaPath(workspaceSlug, projectId, `defects/bugs/${result.bug.id}`) : undefined;

  return (
    <div className="mx-auto flex w-full max-w-[1100px] flex-col gap-5 px-page-x py-5">
      <Link
        href={qaPath(workspaceSlug, projectId, "defects")}
        className="flex w-fit items-center gap-1.5 text-13 text-secondary hover:text-primary"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Defects
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-subtle pb-4">
        <div className="min-w-0">
          <div className="text-13 text-tertiary">
            {result.service_name} / {result.case.key} · {result.run.name}
          </div>
          <h1 className="text-20 font-semibold text-primary">{result.case.title}</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          {result.bug_id ? (
            <Link href={qaPath(workspaceSlug, projectId, `defects/bugs/${result.bug_id}`)}>
              <Button variant="secondary" prependIcon={<Bug className="h-3.5 w-3.5" />}>
                Open the bug
              </Button>
            </Link>
          ) : (
            canEdit &&
            isFailed(result.result) && (
              <Link href={qaPath(workspaceSlug, projectId, `defects/new?run=${runId}&case=${caseId}`)}>
                <Button variant="primary" prependIcon={<Bug className="h-3.5 w-3.5" />}>
                  Create bug from this case
                </Button>
              </Link>
            )
          )}
          <Link href={`${qaPath(workspaceSlug, projectId, "cases")}?service=${result.case.service_id}`}>
            <Button variant="secondary">Open in Test cases</Button>
          </Link>
        </div>
      </div>

      {result.bug && (
        <div className="max-w-[560px] rounded-lg border border-subtle p-3">
          <QaBugStatusControl
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            bugId={result.bug.id}
            status={result.bug.status}
            disabled={!canEdit}
            allowedStatusIds={bugDetail?.allowed_status_ids}
            canChange={bugDetail?.can_change ?? true}
            onChanged={() => {
              void mutate();
              void mutateBug();
              void globalMutate(qaKeys.summary(runId));
            }}
          />
        </div>
      )}

      <DefectDetail
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        runId={runId}
        row={result}
        canEdit={canEdit && result.run.status !== "closed"}
        jamEnabled={settings?.evidence_jam_enabled ?? true}
        nameOf={nameOf}
        bugKey={result.bug?.key}
        bugHref={bugHref}
        onChanged={() => {
          void mutate();
          void globalMutate(qaKeys.summary(runId));
        }}
      />
    </div>
  );
});
