import { useEffect, useRef, useState } from "react";
import useSWR, { mutate } from "swr";
import { ImagePlus, Loader2, RotateCcw, Type } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Input, Loader, TextArea, ToggleSwitch } from "@plane/ui";
import { cn } from "@plane/utils";
// services
import type {
  TAnnouncementFormat,
  TAnnouncementKind,
  TAnnouncementSettings,
} from "@/services/workspace-security.service";
import { apiUrl, workspaceSecurityService } from "@/services/workspace-security.service";
// local imports
import { ANNOUNCEMENT_KINDS, AnnouncementBanner } from "./banner";
import { announcementKey } from "./home-announcement";

type TDraft = {
  is_enabled: boolean;
  format: TAnnouncementFormat;
  kind: TAnnouncementKind;
  title: string;
  description: string;
  image_asset_id: string | null;
  /** where to load the image for the preview */
  image_preview: string | null;
};

const MAX_TITLE = 160;
const MAX_DESCRIPTION = 1000;
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp", "image/gif"];

const draftOf = (settings: TAnnouncementSettings): TDraft => ({
  is_enabled: settings.is_enabled,
  format: settings.format,
  kind: settings.kind,
  title: settings.title,
  description: settings.description,
  image_asset_id: settings.image_asset_id,
  image_preview: apiUrl(settings.image_url),
});

const sameAs = (draft: TDraft, settings: TAnnouncementSettings) =>
  draft.is_enabled === settings.is_enabled &&
  draft.format === settings.format &&
  draft.kind === settings.kind &&
  draft.title === settings.title &&
  draft.description === settings.description &&
  draft.image_asset_id === settings.image_asset_id;

/** Why the draft can't be switched on yet (null when it can) */
function problemOf(draft: TDraft) {
  if (draft.format === "image") return draft.image_asset_id ? null : "Upload a banner image to switch it on.";
  return draft.title.trim() ? null : "Add a title to switch it on.";
}

const errorMessage = (error: unknown, fallback: string): string => {
  const message = (error as { error?: unknown } | undefined)?.error;
  return typeof message === "string" && message ? message : fallback;
};

/**
 * Workspace Settings, Announcement: set up the banner on the home page, see it exactly as members will, and save.
 * Switching it off hides it and keeps everything written here.
 */
export function AnnouncementSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const key = `${announcementKey(workspaceSlug)}_SETTINGS`;
  const { data, error, isLoading } = useSWR(key, () => workspaceSecurityService.getAnnouncement(workspaceSlug), {
    revalidateOnFocus: false,
  });
  const settings = data?.settings ?? null;
  const [draft, setDraft] = useState<TDraft | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (settings) setDraft(draftOf(settings));
  }, [settings]);

  if (isLoading || (!draft && !error)) {
    return (
      <Loader className="space-y-3">
        <Loader.Item height="120px" />
        <Loader.Item height="240px" />
      </Loader>
    );
  }
  if (error || !settings || !draft) {
    return (
      <p className="rounded-xl border border-subtle bg-layer-1 px-4 py-6 text-center text-13 text-tertiary">
        The announcement settings couldn&apos;t be loaded. Only workspace admins can change them.
      </p>
    );
  }

  const isDirty = !sameAs(draft, settings);
  const problem = problemOf(draft);
  const blocked = draft.is_enabled && problem !== null;
  const update = (change: Partial<TDraft>) => setDraft((current) => (current ? { ...current, ...change } : current));

  const uploadImage = async (file: File) => {
    if (!IMAGE_TYPES.includes(file.type)) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not an image", message: "Use a JPEG, PNG, WebP or GIF image." });
      return;
    }
    setIsUploading(true);
    try {
      const uploaded = await workspaceSecurityService.uploadAnnouncementImage(workspaceSlug, file);
      update({ image_asset_id: uploaded.asset_id, image_preview: apiUrl(uploaded.preview_url) });
    } catch (uploadError) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Upload failed",
        message: errorMessage(uploadError, "The image couldn't be uploaded. Try again."),
      });
    } finally {
      setIsUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const save = async () => {
    setIsSaving(true);
    try {
      const saved = await workspaceSecurityService.updateAnnouncement(workspaceSlug, {
        is_enabled: draft.is_enabled,
        format: draft.format,
        kind: draft.kind,
        title: draft.title,
        description: draft.description,
        image_asset_id: draft.image_asset_id,
      });
      await Promise.all([mutate(key), mutate(announcementKey(workspaceSlug))]);
      setDraft(draftOf(saved));
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Announcement saved",
        message: saved.is_enabled
          ? "Everyone in the workspace sees it on the home page."
          : "It is saved but switched off.",
      });
    } catch (saveError) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not saved",
        message: errorMessage(saveError, "The announcement couldn't be saved."),
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* on / off */}
      <div className="flex items-start justify-between gap-4 rounded-xl border border-subtle bg-layer-1 p-4">
        <div>
          <p className="text-14 font-medium text-primary">Show on the home page</p>
          <p className="text-12 text-tertiary">
            {draft.is_enabled
              ? "Everyone in the workspace sees the announcement at the top of their home page."
              : "Switched off: nobody sees it, and what you've written here is kept."}
          </p>
        </div>
        <ToggleSwitch
          value={draft.is_enabled}
          onChange={() => update({ is_enabled: !draft.is_enabled })}
          label={draft.is_enabled ? "Switch the announcement off" : "Switch the announcement on"}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        {/* the form */}
        <div className="flex flex-col gap-5">
          <fieldset className="space-y-2">
            <legend className="text-13 font-medium text-secondary">Format</legend>
            <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Announcement format">
              {(
                [
                  { value: "text", label: "Text announcement", hint: "A title and a description", icon: Type },
                  { value: "image", label: "Image banner", hint: "An uploaded picture", icon: ImagePlus },
                ] as const
              ).map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={draft.format === option.value}
                  onClick={() => update({ format: option.value })}
                  className={cn(
                    "flex items-start gap-2.5 rounded-lg border px-3 py-2.5 text-left transition-colors",
                    draft.format === option.value
                      ? "border-[rgb(160,58,67)] bg-[rgba(160,58,67,0.08)]"
                      : "border-subtle hover:bg-layer-1"
                  )}
                >
                  <option.icon className="mt-0.5 h-4 w-4 flex-shrink-0 text-secondary" />
                  <span>
                    <span className="block text-13 font-medium text-primary">{option.label}</span>
                    <span className="block text-11 text-tertiary">{option.hint}</span>
                  </span>
                </button>
              ))}
            </div>
          </fieldset>

          <fieldset className="space-y-2">
            <legend className="text-13 font-medium text-secondary">Type</legend>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Announcement type">
              {(Object.keys(ANNOUNCEMENT_KINDS) as TAnnouncementKind[]).map((kind) => {
                const style = ANNOUNCEMENT_KINDS[kind];
                const selected = draft.kind === kind;
                return (
                  <button
                    key={kind}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    onClick={() => update({ kind })}
                    className="flex items-start gap-2 rounded-lg border px-3 py-2.5 text-left transition-colors hover:bg-layer-1"
                    style={
                      selected ? { borderColor: `rgb(${style.rgb})`, background: `rgba(${style.rgb},0.1)` } : undefined
                    }
                  >
                    <style.icon className="mt-0.5 h-4 w-4 flex-shrink-0" style={{ color: `rgb(${style.rgb})` }} />
                    <span>
                      <span className="block text-13 font-medium text-primary">{style.label}</span>
                      <span className="block text-11 text-tertiary">{style.hint}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          </fieldset>

          {draft.format === "text" ? (
            <>
              <label className="space-y-1.5">
                <span className="flex justify-between text-13 font-medium text-secondary">
                  Title{" "}
                  <span className="font-normal text-tertiary">
                    {draft.title.length}/{MAX_TITLE}
                  </span>
                </span>
                <Input
                  value={draft.title}
                  maxLength={MAX_TITLE}
                  onChange={(event) => update({ title: event.target.value })}
                  placeholder="e.g. The office is closed on Friday"
                  className="w-full"
                  hasError={draft.is_enabled && !draft.title.trim()}
                />
              </label>
              <label className="space-y-1.5">
                <span className="flex justify-between text-13 font-medium text-secondary">
                  Description{" "}
                  <span className="font-normal text-tertiary">
                    {draft.description.length}/{MAX_DESCRIPTION}
                  </span>
                </span>
                <TextArea
                  value={draft.description}
                  maxLength={MAX_DESCRIPTION}
                  onChange={(event) => update({ description: event.target.value })}
                  placeholder="Add the details people need (optional)."
                  className="min-h-[110px] w-full"
                />
              </label>
            </>
          ) : (
            <div className="space-y-1.5">
              <span className="text-13 font-medium text-secondary">Banner image</span>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => fileInput.current?.click()}
                  disabled={isUploading}
                  prependIcon={isUploading ? <Loader2 className="animate-spin" /> : <ImagePlus />}
                >
                  {isUploading ? "Uploading…" : draft.image_asset_id ? "Replace image" : "Upload image"}
                </Button>
                {draft.image_asset_id && (
                  <Button
                    variant="link"
                    size="sm"
                    onClick={() => update({ image_asset_id: null, image_preview: null })}
                  >
                    Remove
                  </Button>
                )}
                <input
                  ref={fileInput}
                  type="file"
                  accept={IMAGE_TYPES.join(",")}
                  className="hidden"
                  aria-label="Banner image file"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void uploadImage(file);
                  }}
                />
              </div>
              <p className="text-11 text-tertiary">
                JPEG, PNG, WebP or GIF. A wide image (around 1600 × 400) looks best; it is shown whole, never cropped.
              </p>
              <label htmlFor="announcement-image-alt" className="block space-y-1.5 pt-2">
                <span className="text-13 font-medium text-secondary">Alternative text</span>
                <Input
                  id="announcement-image-alt"
                  value={draft.title}
                  maxLength={MAX_TITLE}
                  onChange={(event) => update({ title: event.target.value })}
                  placeholder="Describe the image for screen readers (optional)"
                  className="w-full"
                />
              </label>
            </div>
          )}
        </div>

        {/* the preview */}
        <div className="flex flex-col gap-2">
          <span className="text-13 font-medium text-secondary">Preview</span>
          <div className="rounded-xl border border-dashed border-subtle bg-surface-2 p-3 sm:p-4">
            <AnnouncementBanner
              format={draft.format}
              kind={draft.kind}
              title={draft.title}
              description={draft.description}
              imageUrl={draft.image_preview}
              isPreview
            />
          </div>
          <p className="text-11 text-tertiary">This is exactly how it appears on the home page.</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-end gap-3 border-t border-subtle pt-4">
        {blocked && <p className="mr-auto text-12 text-danger-primary">{problem}</p>}
        {isDirty && (
          <Button variant="secondary" size="sm" onClick={() => setDraft(draftOf(settings))} prependIcon={<RotateCcw />}>
            Discard changes
          </Button>
        )}
        <Button size="sm" onClick={() => void save()} loading={isSaving} disabled={!isDirty || blocked || isUploading}>
          Save announcement
        </Button>
      </div>
    </div>
  );
}
