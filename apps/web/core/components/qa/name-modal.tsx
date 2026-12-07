import { useEffect, useState } from "react";
import { Button } from "@plane/propel/button";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
import { inputClass, labelClass } from "./helpers";

type Props = {
  isOpen: boolean;
  title: string;
  label: string;
  submitLabel: string;
  initialValue?: string;
  placeholder?: string;
  onClose: () => void;
  onSubmit: (value: string) => Promise<void>;
};

/** A one-field dialog, for naming a service. */
export function QaNameModal(props: Props) {
  const { isOpen, title, label, submitLabel, initialValue = "", placeholder, onClose, onSubmit } = props;
  const [value, setValue] = useState(initialValue);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (isOpen) setValue(initialValue);
  }, [isOpen, initialValue]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!value.trim()) return;
    setSaving(true);
    try {
      await onSubmit(value.trim());
      onClose();
    } catch {
      // the caller reports the error; keep the dialog open
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.MD}>
      <form onSubmit={(e) => void submit(e)}>
        <div className="flex flex-col gap-3 p-5 text-left">
          <h3 className="text-16 font-medium text-primary">{title}</h3>
          <div>
            <label className={labelClass} htmlFor="qa-name-input">
              {label}
            </label>
            <input
              id="qa-name-input"
              className={inputClass}
              value={value}
              maxLength={255}
              placeholder={placeholder}
              onChange={(e) => setValue(e.target.value)}
            />
          </div>
        </div>
        <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" loading={saving} disabled={!value.trim()}>
            {submitLabel}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
}
