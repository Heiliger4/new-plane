import { useEffect } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
import { PROJECT_RELEASE_STATUSES } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IProjectRelease, TProjectReleaseFormData, TReleaseStatus } from "@plane/types";
import { CustomSelect, EModalPosition, EModalWidth, Input, ModalCore } from "@plane/ui";
import { renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { getReleaseErrorMessage } from "./helpers";
import { ReleaseLabelSelect } from "./label-select";
import { ReleaseStatusBadge } from "./status-badge";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  /** when set, the modal edits this release instead of creating one */
  data?: IProjectRelease | null;
};

type TFormValues = {
  name: string;
  tag: string;
  status: TReleaseStatus;
  target_date: string | null;
  lead_id: string | null;
  label_ids: string[];
};

const getDefaultValues = (data?: IProjectRelease | null): TFormValues => ({
  name: data?.name ?? "",
  tag: data?.tag ?? "",
  status: data?.status ?? "unreleased",
  target_date: data?.target_date ?? null,
  lead_id: data?.lead_id ?? null,
  label_ids: data?.label_ids ?? [],
});

export const ProjectReleaseModal = observer(function ProjectReleaseModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, projectId, data } = props;
  const router = useAppRouter();
  const { createRelease, updateRelease } = useProjectRelease();
  const {
    control,
    formState: { errors, isSubmitting },
    handleSubmit,
    reset,
  } = useForm<TFormValues>({ defaultValues: getDefaultValues(data) });

  useEffect(() => {
    if (isOpen) reset(getDefaultValues(data));
  }, [isOpen, data, reset]);

  const handleClose = () => {
    if (isSubmitting) return;
    onClose();
  };

  const onSubmit = async (values: TFormValues) => {
    const payload: TProjectReleaseFormData = { ...values, name: values.name.trim(), tag: values.tag.trim() };
    try {
      if (data) {
        await updateRelease(workspaceSlug, projectId, data.id, payload);
        setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: "Release updated." });
        onClose();
      } else {
        const release = await createRelease(workspaceSlug, projectId, payload);
        setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: "Release created." });
        onClose();
        router.push(`/${workspaceSlug}/projects/${projectId}/releases/${release.id}`);
      }
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getReleaseErrorMessage(error) });
    }
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={handleClose} position={EModalPosition.TOP} width={EModalWidth.XXL}>
      <form onSubmit={(event) => void handleSubmit(onSubmit)(event)}>
        <div className="space-y-4 p-5">
          <h3 className="text-18 font-medium text-secondary">{data ? "Update release" : "Create release"}</h3>
          <div className="flex flex-col gap-3 sm:flex-row">
            <div className="flex-grow space-y-1">
              <Controller
                control={control}
                name="name"
                rules={{
                  validate: (value) => value.trim().length > 0 || "Release name is required.",
                  maxLength: { value: 255, message: "Release name must be at most 255 characters." },
                }}
                render={({ field: { value, onChange } }) => (
                  <Input
                    id="release-name"
                    name="name"
                    value={value}
                    onChange={onChange}
                    hasError={Boolean(errors.name)}
                    placeholder="Release name, e.g. v2.3.0 Release"
                    className="w-full text-14"
                    autoFocus
                  />
                )}
              />
              <span className="text-11 text-danger-primary">{errors?.name?.message?.toString()}</span>
            </div>
            <Controller
              control={control}
              name="tag"
              rules={{ maxLength: { value: 64, message: "Tag must be at most 64 characters." } }}
              render={({ field: { value, onChange } }) => (
                <Input
                  id="release-tag"
                  name="tag"
                  value={value}
                  onChange={onChange}
                  hasError={Boolean(errors.tag)}
                  placeholder="Tag, e.g. v2.3.0"
                  className="w-full text-14 sm:w-40"
                />
              )}
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Controller
              control={control}
              name="status"
              render={({ field: { value, onChange } }) => (
                <CustomSelect
                  value={value}
                  onChange={onChange}
                  label={<ReleaseStatusBadge status={value} />}
                  buttonClassName="h-7 rounded border border-strong px-2"
                >
                  {PROJECT_RELEASE_STATUSES.map((status) => (
                    <CustomSelect.Option key={status.key} value={status.key}>
                      {status.label}
                    </CustomSelect.Option>
                  ))}
                </CustomSelect>
              )}
            />
            <Controller
              control={control}
              name="target_date"
              render={({ field: { value, onChange } }) => (
                <div className="h-7">
                  <DateDropdown
                    value={value}
                    onChange={(date) => onChange(date ? (renderFormattedPayloadDate(date) ?? null) : null)}
                    buttonVariant="border-with-text"
                    placeholder="Target date"
                  />
                </div>
              )}
            />
            <Controller
              control={control}
              name="lead_id"
              render={({ field: { value, onChange } }) => (
                <div className="h-7">
                  <MemberDropdown
                    projectId={projectId}
                    value={value}
                    onChange={(leadId) => onChange(leadId === value ? null : leadId)}
                    multiple={false}
                    buttonVariant="border-with-text"
                    placeholder="Release lead"
                  />
                </div>
              )}
            />
          </div>
          <div className="rounded-md border border-subtle px-2 py-1">
            <Controller
              control={control}
              name="label_ids"
              render={({ field: { value, onChange } }) => (
                <ReleaseLabelSelect
                  workspaceSlug={workspaceSlug}
                  projectId={projectId}
                  value={value}
                  onChange={onChange}
                />
              )}
            />
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 border-t border-subtle px-5 py-4">
          <Button variant="secondary" size="lg" onClick={handleClose} type="button">
            Cancel
          </Button>
          <Button variant="primary" size="lg" type="submit" loading={isSubmitting}>
            {data ? (isSubmitting ? "Updating" : "Update release") : isSubmitting ? "Creating" : "Create release"}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
});
