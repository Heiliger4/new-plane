import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { GitBranch } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { IKPIFormula, IKPIVersionDimension, TKPIVersionUpdate } from "@plane/types";
import { CustomSelect, EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
// local imports
import { getDataSourceLabel } from "../registry";

type Props = {
  isOpen: boolean;
  formulas: IKPIFormula[];
  /** set when editing an existing dimension */
  dimension: IKPIVersionDimension | null;
  isLocked: boolean;
  onClose: () => void;
  onSubmit: (data: TKPIVersionUpdate) => Promise<boolean>;
};

/** Add a dimension that reuses a registered formula, or rename / reweight an existing one. */
export const KPIDimensionModal = observer(function KPIDimensionModal(props: Props) {
  const { isOpen, formulas, dimension, isLocked, onClose, onSubmit } = props;
  const [label, setLabel] = useState("");
  const [shortLabel, setShortLabel] = useState("");
  const [weight, setWeight] = useState("10");
  const [formulaKey, setFormulaKey] = useState("lead_rating");
  const [description, setDescription] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setLabel(dimension?.label ?? "");
    setShortLabel(dimension?.short_label ?? "");
    setWeight(String(dimension ? dimension.weight : 10));
    setFormulaKey(dimension?.formula ?? "lead_rating");
    setDescription(dimension?.description ?? "");
  }, [isOpen, dimension]);

  const formula = formulas.find((item) => item.key === formulaKey);
  const weightValue = Number(weight);
  const isValid = label.trim() && Number.isInteger(weightValue) && weightValue >= 0 && weightValue <= 100;

  const handleSubmit = async () => {
    setIsSubmitting(true);
    const data: TKPIVersionUpdate = dimension
      ? {
          dimensions: [
            {
              key: dimension.key,
              label: label.trim(),
              short_label: shortLabel.trim(),
              description: description.trim(),
              ...(dimension.enabled ? { weight: weightValue } : {}),
            },
          ],
        }
      : {
          add_dimension: {
            label: label.trim(),
            short_label: shortLabel.trim(),
            formula: formulaKey,
            weight: weightValue,
            description: description.trim(),
          },
        };
    const saved = await onSubmit(data);
    setIsSubmitting(false);
    if (saved) onClose();
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XL}>
      <div className="space-y-4 p-5">
        <h3 className="text-16 font-medium text-primary">
          {dimension ? "Edit evaluation dimension" : "Add evaluation dimension"}
        </h3>
        <div className="space-y-1">
          <span className="block text-12 font-medium text-secondary">Dimension name *</span>
          <Input
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            placeholder="e.g. Communication"
            className="w-full"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1">
            <span className="block text-12 font-medium text-secondary">Short key / tag</span>
            <Input
              value={shortLabel}
              onChange={(event) => setShortLabel(event.target.value)}
              placeholder="e.g. Comms"
              className="w-full"
            />
          </div>
          <div className="space-y-1">
            <span className="block text-12 font-medium text-secondary">Benchmark weight (%) *</span>
            <Input
              type="number"
              min={0}
              max={100}
              value={weight}
              onChange={(event) => setWeight(event.target.value)}
              disabled={!!dimension && !dimension.enabled}
              className="w-full"
            />
          </div>
        </div>
        <div className="space-y-1">
          <span className="block text-12 font-medium text-secondary">Calculation formula *</span>
          <CustomSelect
            value={formulaKey}
            label={formula ? `${formula.label} · ${formula.formula}` : "Select a formula"}
            onChange={(key: string) => setFormulaKey(key)}
            disabled={!!dimension}
            buttonClassName="w-full rounded-md border border-subtle px-3 py-1.5 text-13 text-left"
            input
          >
            {formulas.map((item) => (
              <CustomSelect.Option key={item.key} value={item.key}>
                <div className="flex flex-col">
                  <span className="text-13 text-primary">{item.label}</span>
                  <span className="text-11 text-tertiary">
                    {item.formula} · {getDataSourceLabel(item.source)}
                  </span>
                </div>
              </CustomSelect.Option>
            ))}
          </CustomSelect>
          {dimension && (
            <p className="text-11 text-tertiary">A dimension keeps its formula; add a new one to change it.</p>
          )}
        </div>
        <div className="space-y-1">
          <span className="block text-12 font-medium text-secondary">Description & data source</span>
          <TextArea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder={formula?.description}
            className="min-h-16 w-full text-13"
          />
        </div>
        {isLocked && (
          <p className="flex items-start gap-2 rounded-md bg-layer-1 px-3 py-2 text-12 text-secondary">
            <GitBranch className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
            This version is enforced, so saving creates a new draft and leaves it intact.
          </p>
        )}
      </div>
      <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="primary" onClick={() => void handleSubmit()} loading={isSubmitting} disabled={!isValid}>
          Save dimension
        </Button>
      </div>
    </ModalCore>
  );
});
