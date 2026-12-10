import { useEffect } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TPlanDeliverableFormData, TPlanPhase } from "@plane/types";
import { CustomSelect, EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
import { renderFormattedPayloadDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
// local imports
import { getPlanErrorMessage, planService } from "./helpers";

type TFormValues = Pick<
  TPlanDeliverableFormData,
  "name" | "phase_id" | "owner_id" | "start_date" | "due_date" | "description"
>;

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  phases: TPlanPhase[];
  /** the phase a new deliverable goes in */
  phaseId?: string;
  /** set to edit this deliverable */
  data?: (TFormValues & { id: string }) | null;
  onSaved: (deliverableId: string, created: boolean) => void;
};

export const PlanDeliverableModal = observer(function PlanDeliverableModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, projectId, phases, phaseId, data, onSaved } = props;
  const defaults = (): TFormValues => ({
    name: data?.name ?? "",
    phase_id: data?.phase_id ?? phaseId ?? phases[0]?.id ?? "",
    owner_id: data?.owner_id ?? null,
    start_date: data?.start_date ?? null,
    due_date: data?.due_date ?? null,
    description: data?.description ?? "",
  });
  const {
    control,
    formState: { errors, isSubmitting },
    handleSubmit,
    reset,
  } = useForm<TFormValues>({ defaultValues: defaults() });

  useEffect(() => {
    if (isOpen) reset(defaults());
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, data, phaseId]);

  const handleClose = () => {
    if (!isSubmitting) onClose();
  };

  const onSubmit = async (values: TFormValues) => {
    const payload = { ...values, name: values.name.trim() };
    try {
      const saved = data
        ? await planService.updateDeliverable(workspaceSlug, projectId, data.id, payload)
        : await planService.createDeliverable(workspaceSlug, projectId, payload);
      onSaved(saved.id, !data);
      onClose();
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getPlanErrorMessage(error) });
    }
  };

  const toPayloadDate = (date: Date | null) => (date ? (renderFormattedPayloadDate(date) ?? null) : null);

  return (
    <ModalCore isOpen={isOpen} handleClose={handleClose} position={EModalPosition.TOP} width={EModalWidth.XXL}>
      <form onSubmit={(event) => void handleSubmit(onSubmit)(event)}>
        <div className="space-y-4 p-5">
          <h3 className="text-18 font-medium text-secondary">{data ? "Edit deliverable" : "Add deliverable"}</h3>
          <div className="space-y-1">
            <Controller
              control={control}
              name="name"
              rules={{ validate: (value) => value.trim().length > 0 || "Name the deliverable." }}
              render={({ field: { value, onChange } }) => (
                <Input
                  id="deliverable-name"
                  value={value}
                  onChange={onChange}
                  hasError={Boolean(errors.name)}
                  placeholder="e.g. ERP Admin Portal integration"
                  className="w-full text-14"
                />
              )}
            />
            <span className="text-11 text-danger-primary">{errors.name?.message}</span>
          </div>
          <Controller
            control={control}
            name="description"
            render={({ field: { value, onChange } }) => (
              <TextArea
                id="deliverable-description"
                value={value}
                onChange={onChange}
                placeholder="Description (optional)"
                className="min-h-20 w-full text-13"
              />
            )}
          />
          <div className="flex flex-wrap items-center gap-2">
            <Controller
              control={control}
              name="phase_id"
              render={({ field: { value, onChange } }) => (
                <CustomSelect
                  value={value}
                  onChange={onChange}
                  label={phases.find((phase) => phase.id === value)?.name ?? "Phase"}
                  buttonClassName="h-7 rounded border border-strong px-2 text-12"
                >
                  {phases.map((phase) => (
                    <CustomSelect.Option key={phase.id} value={phase.id}>
                      {phase.name}
                    </CustomSelect.Option>
                  ))}
                </CustomSelect>
              )}
            />
            <Controller
              control={control}
              name="owner_id"
              render={({ field: { value, onChange } }) => (
                <div className="h-7">
                  <MemberDropdown
                    showUserDetails
                    projectId={projectId}
                    value={value}
                    onChange={(ownerId) => onChange(ownerId === value ? null : ownerId)}
                    multiple={false}
                    buttonVariant="border-with-text"
                    placeholder="Owner"
                  />
                </div>
              )}
            />
            <Controller
              control={control}
              name="start_date"
              render={({ field: { value, onChange } }) => (
                <div className="h-7">
                  <DateDropdown
                    value={value}
                    onChange={(date) => onChange(toPayloadDate(date))}
                    buttonVariant="border-with-text"
                    placeholder="Start"
                  />
                </div>
              )}
            />
            <Controller
              control={control}
              name="due_date"
              render={({ field: { value, onChange } }) => (
                <div className="h-7">
                  <DateDropdown
                    value={value}
                    onChange={(date) => onChange(toPayloadDate(date))}
                    buttonVariant="border-with-text"
                    placeholder="Due"
                  />
                </div>
              )}
            />
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 border-t border-subtle px-5 py-4">
          <Button variant="secondary" size="lg" onClick={handleClose} type="button">
            Cancel
          </Button>
          <Button variant="primary" size="lg" type="submit" loading={isSubmitting}>
            {data ? "Save" : "Add"}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
});
