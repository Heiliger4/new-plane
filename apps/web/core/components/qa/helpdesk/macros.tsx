import { useState } from "react";
import useSWR from "swr";
import { Pencil, Plus, Trash2 } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaMacro } from "@plane/types";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
import { cn } from "@plane/utils";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { inputClass, labelClass, qaToastError } from "../helpers";
import { useQaDefectStatuses, useQaOptions } from "../result-values";
import { QaSelect } from "../select";
import { useQaTracker } from "../tracker-context";

const macrosKey = (projectId: string, trackerId: string | undefined) => `QA_MACROS_${projectId}_${trackerId}`;

export const useQaMacros = (workspaceSlug: string, projectId: string) => {
  const { tracker } = useQaTracker();
  const { data } = useSWR(tracker ? macrosKey(projectId, tracker.id) : null, () =>
    qaService.listMacros(workspaceSlug, projectId)
  );
  return data ?? [];
};

type Draft = Pick<TQaMacro, "name" | "kind" | "body" | "status_id" | "priority">;
const EMPTY: Draft = { name: "", kind: "reply", body: "", status_id: null, priority: "" };

function MacroForm(props: {
  workspaceSlug: string;
  initial: Draft;
  onCancel: () => void;
  onSave: (draft: Draft) => Promise<void>;
}) {
  const { workspaceSlug, initial, onCancel, onSave } = props;
  const [draft, setDraft] = useState<Draft>(initial);
  const [saving, setSaving] = useState(false);
  const { data: statuses = [] } = useQaDefectStatuses(workspaceSlug);
  const { options: priorities } = useQaOptions("priority", workspaceSlug);
  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));

  return (
    <form
      className="flex flex-col gap-3 rounded-lg border border-subtle p-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (!draft.name.trim()) return;
        setSaving(true);
        void onSave({ ...draft, name: draft.name.trim() }).finally(() => setSaving(false));
      }}
    >
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label className={labelClass} htmlFor="qa-macro-name">
            Name
          </label>
          <input
            id="qa-macro-name"
            className={inputClass}
            value={draft.name}
            maxLength={255}
            onChange={(e) => set({ name: e.target.value })}
          />
        </div>
        <div>
          <span className={labelClass}>Kind</span>
          <QaSelect
            ariaLabel="Kind"
            value={draft.kind}
            onChange={(kind) => set({ kind: kind as Draft["kind"] })}
            options={[
              { value: "reply", label: "Reply" },
              { value: "note", label: "Note" },
            ]}
          />
        </div>
        <div>
          <span className={labelClass}>Sets status</span>
          <QaSelect
            ariaLabel="Sets status"
            value={draft.status_id ?? ""}
            onChange={(id) => set({ status_id: id || null })}
            options={[{ value: "", label: "Keep" }, ...statuses.map((s) => ({ value: s.id, label: s.name }))]}
          />
        </div>
        <div>
          <span className={labelClass}>Sets priority</span>
          <QaSelect
            ariaLabel="Sets priority"
            value={draft.priority}
            onChange={(priority) => set({ priority })}
            options={[{ value: "", label: "Keep" }, ...priorities.map((p) => ({ value: p.key, label: p.name }))]}
          />
        </div>
      </div>
      <div>
        <label className={labelClass} htmlFor="qa-macro-body">
          Text
        </label>
        <textarea
          id="qa-macro-body"
          className={inputClass}
          rows={3}
          value={draft.body}
          onChange={(e) => set({ body: e.target.value })}
        />
      </div>
      <div className="flex justify-end gap-2">
        <Button variant="secondary" size="sm" type="button" onClick={onCancel}>
          Cancel
        </Button>
        <Button variant="primary" size="sm" type="submit" loading={saving} disabled={!draft.name.trim()}>
          Save
        </Button>
      </div>
    </form>
  );
}

/** Saved answers: their text and the status and priority they set. */
export function QaMacrosModal(props: {
  workspaceSlug: string;
  projectId: string;
  isOpen: boolean;
  onClose: () => void;
}) {
  const { workspaceSlug, projectId, isOpen, onClose } = props;
  const { tracker } = useQaTracker();
  const key = tracker ? macrosKey(projectId, tracker.id) : null;
  const { data: macros = [], mutate } = useSWR(key, () => qaService.listMacros(workspaceSlug, projectId));
  const { data: statuses = [] } = useQaDefectStatuses(workspaceSlug);
  const [editing, setEditing] = useState<string | "new" | null>(null);

  const save = async (draft: Draft) => {
    try {
      if (editing === "new") await qaService.createMacro(workspaceSlug, projectId, draft);
      else if (editing) await qaService.updateMacro(workspaceSlug, projectId, editing, draft);
      await mutate();
      setEditing(null);
    } catch (error) {
      qaToastError(error);
    }
  };

  const remove = async (id: string) => {
    try {
      await qaService.deleteMacro(workspaceSlug, projectId, id);
      await mutate();
    } catch (error) {
      qaToastError(error);
    }
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XXL}>
      <div className="flex max-h-[80vh] flex-col gap-3 p-5 text-left">
        <div className="flex items-center justify-between">
          <h3 className="text-16 font-medium text-primary">Macros</h3>
          {editing === null && (
            <Button variant="secondary" size="sm" prependIcon={<Plus />} onClick={() => setEditing("new")}>
              Macro
            </Button>
          )}
        </div>
        <div className="vertical-scrollbar flex scrollbar-sm min-h-0 flex-col gap-2 overflow-y-auto">
          {editing === "new" && (
            <MacroForm workspaceSlug={workspaceSlug} initial={EMPTY} onCancel={() => setEditing(null)} onSave={save} />
          )}
          {macros.map((macro) =>
            editing === macro.id ? (
              <MacroForm
                key={macro.id}
                workspaceSlug={workspaceSlug}
                initial={macro}
                onCancel={() => setEditing(null)}
                onSave={save}
              />
            ) : (
              <div key={macro.id} className="flex items-start gap-3 rounded-lg border border-subtle p-3">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-13 font-medium text-primary">
                    {macro.name}
                    <span
                      className={cn(
                        "font-normal rounded px-1.5 text-11",
                        macro.kind === "note" ? "bg-warning-subtle text-warning-primary" : "bg-layer-1 text-secondary"
                      )}
                    >
                      {macro.kind === "note" ? "Note" : "Reply"}
                    </span>
                    {macro.status_id && (
                      <span className="font-normal text-11 text-tertiary">
                        → {statuses.find((s) => s.id === macro.status_id)?.name}
                      </span>
                    )}
                  </div>
                  {macro.body && <p className="mt-1 line-clamp-2 text-12 text-secondary">{macro.body}</p>}
                </div>
                <button
                  type="button"
                  aria-label="Edit"
                  className="text-tertiary hover:text-primary"
                  onClick={() => setEditing(macro.id)}
                >
                  <Pencil className="size-3.5" />
                </button>
                <button
                  type="button"
                  aria-label="Delete"
                  className="text-tertiary hover:text-danger-primary"
                  onClick={() => void remove(macro.id)}
                >
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            )
          )}
          {!macros.length && editing === null && <p className="py-6 text-center text-13 text-tertiary">No macros</p>}
        </div>
        <div className="flex justify-end">
          <Button variant="secondary" size="sm" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
    </ModalCore>
  );
}
