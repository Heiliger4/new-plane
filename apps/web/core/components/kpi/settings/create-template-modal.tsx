import { useEffect, useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { IKPITemplate } from "@plane/types";
import { CustomSelect, EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";
// local imports
import { notifyError, notifySuccess } from "./common";

type Props = {
  workspaceSlug: string;
  isOpen: boolean;
  templates: IKPITemplate[];
  onClose: () => void;
  onCreated: (template: IKPITemplate) => Promise<void>;
};

export const CreateKPITemplateModal = observer(function CreateKPITemplateModal(props: Props) {
  const { workspaceSlug, isOpen, templates, onClose, onCreated } = props;
  const presets = templates.filter((template) => template.is_configured && !template.is_custom);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [baseKey, setBaseKey] = useState("development");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setName("");
    setDescription("");
    setBaseKey("development");
  }, [isOpen]);

  const handleCreate = async () => {
    setIsSubmitting(true);
    try {
      const template = await kpiFrameworkService.createTemplate(workspaceSlug, {
        name: name.trim(),
        description: description.trim(),
        base_template_key: baseKey,
      });
      notifySuccess("KPI template created", `${template.name} starts at v1.0. Teamspaces can now select it.`);
      await onCreated(template);
      onClose();
    } catch (error) {
      notifyError(error, "The KPI template could not be created.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XL}>
      <div className="space-y-4 p-5">
        <h3 className="text-16 font-medium text-primary">Create KPI template</h3>
        <div className="space-y-1">
          <span className="block text-12 font-medium text-secondary">Template name *</span>
          <Input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Data & Analytics KPI"
            className="w-full"
          />
        </div>
        <div className="space-y-1">
          <span className="block text-12 font-medium text-secondary">Description</span>
          <TextArea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Who this template evaluates"
            className="min-h-16 w-full text-13"
          />
        </div>
        <div className="space-y-1">
          <span className="block text-12 font-medium text-secondary">Start from *</span>
          <CustomSelect
            value={baseKey}
            label={presets.find((template) => template.key === baseKey)?.name ?? "Select a template"}
            onChange={(key: string) => setBaseKey(key)}
            buttonClassName="w-full rounded-md border border-subtle px-3 py-1.5 text-13"
            input
          >
            {presets.map((template) => (
              <CustomSelect.Option key={template.key} value={template.key}>
                {template.name}
              </CustomSelect.Option>
            ))}
          </CustomSelect>
          <p className="text-11 text-tertiary">
            The new template copies its dimensions and default weights. You can change them in its studio.
          </p>
        </div>
      </div>
      <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="primary" onClick={() => void handleCreate()} loading={isSubmitting} disabled={!name.trim()}>
          Create template
        </Button>
      </div>
    </ModalCore>
  );
});
