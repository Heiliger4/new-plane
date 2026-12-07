import { useEffect, useState } from "react";
import { Button } from "@plane/propel/button";
import type { TPlanPhase } from "@plane/types";
import { EModalPosition, EModalWidth, Input, ModalCore } from "@plane/ui";

type Props = {
  isOpen: boolean;
  phase?: TPlanPhase;
  onClose: () => void;
  onSubmit: (name: string) => Promise<void>;
};

export function PlanPhaseModal(props: Props) {
  const { isOpen, phase, onClose, onSubmit } = props;
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (isOpen) setName(phase?.name ?? "");
  }, [isOpen, phase]);

  const submit = async () => {
    if (!name.trim()) return;
    setSaving(true);
    await onSubmit(name.trim());
    setSaving(false);
    onClose();
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.MD}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div className="space-y-3 p-5">
          <h3 className="text-16 font-medium text-secondary">{phase ? "Rename phase" : "Add phase"}</h3>
          <Input
            id="phase-name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Integration"
            className="w-full text-14"
          />
        </div>
        <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
          <Button variant="secondary" size="sm" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" size="sm" type="submit" loading={saving} disabled={!name.trim()}>
            {phase ? "Save" : "Add"}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
}
