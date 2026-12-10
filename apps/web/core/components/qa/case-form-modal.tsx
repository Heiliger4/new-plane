import { useEffect, useState } from "react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaService, TQaTestCase, TQaTestCaseFormData } from "@plane/types";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaSelect } from "./select";
import { QaStepsInput } from "./steps-input";
import { useQaOptions } from "./result-values";
import { inputClass, labelClass, qaToastError } from "./helpers";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onSaved: (testCase: TQaTestCase) => void;
  workspaceSlug: string;
  projectId: string;
  services: TQaService[];
  defaultServiceId?: string;
  /** when given, the form edits this case */
  data?: TQaTestCase;
};

const empty = (serviceId?: string): TQaTestCaseFormData => ({
  service_id: serviceId,
  section_id: null,
  title: "",
  description: "",
  category: "",
  automation: false,
  precondition: "",
  steps: "",
  expected_result: "",
  is_smoke: false,
});

export function QaCaseFormModal(props: Props) {
  const { options: severities } = useQaOptions("severity", props.workspaceSlug);
  const { isOpen, onClose, onSaved, workspaceSlug, projectId, services, defaultServiceId, data } = props;
  const [form, setForm] = useState<TQaTestCaseFormData>(empty(defaultServiceId));
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setForm(
      data
        ? {
            service_id: data.service_id,
            section_id: data.section_id,
            title: data.title,
            description: data.description ?? "",
            category: data.category,
            automation: data.automation,
            precondition: data.precondition ?? "",
            steps: data.steps ?? "",
            expected_result: data.expected_result ?? "",
            is_smoke: data.is_smoke,
          }
        : empty(defaultServiceId ?? services[0]?.id)
    );
  }, [isOpen, data, defaultServiceId, services]);

  const service = services.find((s) => s.id === form.service_id);
  const set = <K extends keyof TQaTestCaseFormData>(key: K, value: TQaTestCaseFormData[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.title.trim() || !form.service_id) return;
    setSaving(true);
    try {
      const payload = { ...form, title: form.title.trim() };
      const saved = data
        ? await qaService.updateCase(workspaceSlug, projectId, data.id, { ...payload, service_id: undefined })
        : await qaService.createCase(workspaceSlug, projectId, payload);
      onSaved(saved);
      onClose();
    } catch (error) {
      qaToastError(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XXL}>
      <form onSubmit={(e) => void submit(e)}>
        <div className="flex flex-col gap-4 p-5 text-left">
          <h3 className="text-18 font-medium text-primary">{data ? `Edit ${data.key}` : "New test case"}</h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <span className={labelClass}>Service</span>
              <QaSelect
                ariaLabel="Service"
                value={form.service_id ?? ""}
                disabled={!!data}
                onChange={(value) => setForm((f) => ({ ...f, service_id: value, section_id: null }))}
                options={services.map((s) => ({ value: s.id, label: s.name }))}
              />
            </div>
            <div>
              <span className={labelClass}>Section</span>
              <QaSelect
                ariaLabel="Section"
                value={form.section_id ?? ""}
                onChange={(value) => set("section_id", value || null)}
                options={[
                  { value: "", label: "No section" },
                  ...(service?.sections ?? []).map((s) => ({ value: s.id, label: s.name })),
                ]}
              />
            </div>
          </div>
          <div>
            <label className={labelClass} htmlFor="qa-case-title">
              Title
            </label>
            <input
              id="qa-case-title"
              className={inputClass}
              value={form.title}
              maxLength={500}
              required
              onChange={(e) => set("title", e.target.value)}
              placeholder="Search a device by phone number"
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="qa-case-description">
              Description
            </label>
            <textarea
              id="qa-case-description"
              className={inputClass}
              rows={2}
              value={form.description}
              onChange={(e) => set("description", e.target.value)}
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <span className={labelClass}>Category</span>
              <QaSelect
                ariaLabel="Category"
                value={form.category ?? ""}
                onChange={(value) => set("category", value as TQaTestCaseFormData["category"])}
                options={[{ value: "", label: "Not set" }, ...severities.map((c) => ({ value: c.key, label: c.name }))]}
              />
            </div>
            <label className="flex items-center gap-2 pt-5 text-13 text-primary">
              <input
                type="checkbox"
                checked={!!form.automation}
                onChange={(e) => set("automation", e.target.checked)}
              />
              Automated
            </label>
            <label className="flex items-center gap-2 pt-5 text-13 text-primary">
              <input type="checkbox" checked={!!form.is_smoke} onChange={(e) => set("is_smoke", e.target.checked)} />
              In the smoke set
            </label>
          </div>
          <div>
            <label className={labelClass} htmlFor="qa-case-pre">
              Precondition
            </label>
            <textarea
              id="qa-case-pre"
              className={inputClass}
              rows={2}
              value={form.precondition}
              onChange={(e) => set("precondition", e.target.value)}
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="qa-case-steps">
              Steps to reproduce
            </label>
            <QaStepsInput
              id="qa-case-steps"
              className={inputClass}
              rows={4}
              value={form.steps ?? ""}
              onChange={(value) => set("steps", value)}
              placeholder={"1. Log in\n2. Open Unlink Device"}
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="qa-case-expected">
              Expected result
            </label>
            <textarea
              id="qa-case-expected"
              className={inputClass}
              rows={2}
              value={form.expected_result}
              onChange={(e) => set("expected_result", e.target.value)}
            />
          </div>
        </div>
        <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" loading={saving} disabled={!form.title.trim() || !form.service_id}>
            {data ? "Save" : "Add test case"}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
}
