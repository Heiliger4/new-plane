import React, { useEffect } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
// plane imports
import type { EIssuesStoreType, TIssue } from "@plane/types";
// local imports
import {
  WORK_ITEM_CREATION_BLOCKED,
  useFeaturePermissions,
} from "@/components/workspace-roles/use-feature-permissions";
import { CreateUpdateIssueModalBase } from "./base";
import { IssueModalProvider } from "./provider";

export interface IssuesModalProps {
  data?: Partial<TIssue>;
  isOpen: boolean;
  onClose: () => void;
  beforeFormSubmit?: () => Promise<void>;
  onSubmit?: (res: TIssue) => Promise<void>;
  withDraftIssueWrapper?: boolean;
  storeType?: EIssuesStoreType;
  isDraft?: boolean;
  fetchIssueDetails?: boolean;
  moveToIssue?: boolean;
  modalTitle?: string;
  primaryButtonText?: {
    default: string;
    loading: string;
  };
  isProjectSelectionDisabled?: boolean;
  templateId?: string;
  allowedProjectIds?: string[];
  showActionItemsOnUpdate?: boolean;
}

export const CreateUpdateIssueModal = observer(function CreateUpdateIssueModal(props: IssuesModalProps) {
  // router params
  const { cycleId, moduleId, workspaceSlug } = useParams();
  const { canCreateWorkItems } = useFeaturePermissions(workspaceSlug?.toString());
  // creating (not editing) a work item when the person's teamspace can't: say why instead of opening the form
  const isBlocked = props.isOpen && !props.data?.id && !canCreateWorkItems;
  useEffect(() => {
    if (!isBlocked) return;
    setToast({ type: TOAST_TYPE.WARNING, title: "Can't create work items", message: WORK_ITEM_CREATION_BLOCKED });
    props.onClose();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isBlocked]);
  // derived values
  const dataForPreload = {
    ...props.data,
    cycle_id: props.data?.cycle_id ? props.data?.cycle_id : cycleId ? cycleId.toString() : null,
    module_ids: props.data?.module_ids ? props.data?.module_ids : moduleId ? [moduleId.toString()] : null,
  };

  if (!props.isOpen || isBlocked) return null;
  return (
    <IssueModalProvider
      templateId={props.templateId}
      dataForPreload={dataForPreload}
      allowedProjectIds={props.allowedProjectIds}
    >
      <CreateUpdateIssueModalBase {...props} />
    </IssueModalProvider>
  );
});
