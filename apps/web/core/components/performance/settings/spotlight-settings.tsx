import { useRef, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { ImagePlus, Link2, Trash2 } from "lucide-react";
// plane imports
import { LEADERBOARD_SIZES } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IPerformanceSetting } from "@plane/types";
import { CustomSelect, Input, Loader, ToggleSwitch } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// hooks
import { usePerformance } from "@/hooks/store/use-performance";
// local imports
import { getErrorMessage } from "../utils";

type Props = {
  workspaceSlug: string;
  isAdmin: boolean;
};

const notifyError = (error: unknown, fallback: string) =>
  setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: getErrorMessage(error, fallback) });

function SettingRow(props: { title: string; description: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
      <div className="min-w-0">
        <p className="text-13 font-medium text-primary">{props.title}</p>
        <p className="text-12 text-tertiary">{props.description}</p>
      </div>
      {props.children}
    </div>
  );
}

export const SpotlightSettings = observer(function SpotlightSettings(props: Props) {
  const { workspaceSlug, isAdmin } = props;
  // refs
  const fileInputRef = useRef<HTMLInputElement>(null);
  // states
  const [title, setTitle] = useState("");
  const [imageUrl, setImageUrl] = useState("");
  const [isUploading, setIsUploading] = useState(false);
  // store hooks
  const {
    settingsMap,
    awardImageMap,
    updateSettings,
    fetchAwardImages,
    uploadAwardImage,
    addAwardImageUrl,
    updateAwardImage,
    deleteAwardImage,
  } = usePerformance();
  const settings = settingsMap[workspaceSlug];
  const images = awardImageMap[workspaceSlug];

  useSWR(`PERFORMANCE_AWARD_IMAGES_${workspaceSlug}`, () => fetchAwardImages(workspaceSlug));

  const save = async (data: Partial<IPerformanceSetting>) => {
    try {
      await updateSettings(workspaceSlug, data);
    } catch (error) {
      notifyError(error, "The setting could not be saved.");
    }
  };

  const handleUpload = async (file: File | undefined) => {
    if (!file) return;
    setIsUploading(true);
    try {
      await uploadAwardImage(workspaceSlug, title.trim() || file.name.replace(/\.[^.]+$/, ""), file);
      setTitle("");
    } catch (error) {
      notifyError(error, "The picture could not be uploaded.");
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleAddUrl = async () => {
    if (!imageUrl.trim()) return;
    try {
      await addAwardImageUrl(workspaceSlug, title.trim() || "Award", imageUrl.trim());
      setTitle("");
      setImageUrl("");
    } catch (error) {
      notifyError(error, "The picture could not be added.");
    }
  };

  if (!settings) return null;
  const activeCount = images?.filter((image) => image.is_active).length ?? 0;

  return (
    <div className="space-y-6">
      <div className="divide-y divide-subtle rounded-md border border-subtle">
        <SettingRow
          title="Show on the dashboard"
          description="The Hall of fame (Employee of the Month) at the top of the workspace home page."
        >
          <ToggleSwitch
            value={settings.is_spotlight_enabled}
            disabled={!isAdmin}
            onChange={() => save({ is_spotlight_enabled: !settings.is_spotlight_enabled })}
          />
        </SettingRow>
        <SettingRow
          title="Award pictures shown"
          description={`How many of your active award pictures float on the home page Hall of fame. You have ${activeCount} active, so up to ${Math.min(activeCount, settings.award_display_count)} show.`}
        >
          <Input
            type="number"
            min={3}
            max={20}
            disabled={!isAdmin}
            defaultValue={settings.award_display_count}
            onBlur={(e) => {
              const value = Number(e.target.value);
              if (value !== settings.award_display_count) save({ award_display_count: value });
            }}
            className="h-8 w-20"
          />
        </SettingRow>
        <SettingRow
          title="Leaderboard size"
          description="How many people the home page race and the Leaderboard tab show (the Leaderboard tab can still show everyone)."
        >
          <CustomSelect
            value={settings.leaderboard_size}
            label={`Top ${settings.leaderboard_size}`}
            disabled={!isAdmin}
            onChange={(value: number) => save({ leaderboard_size: value })}
            buttonClassName="rounded-md border border-subtle px-3 py-1 text-13"
            input
          >
            {LEADERBOARD_SIZES.map((size) => (
              <CustomSelect.Option key={size} value={size}>
                Top {size}
              </CustomSelect.Option>
            ))}
          </CustomSelect>
        </SettingRow>
      </div>

      <div>
        <div className="flex items-center justify-between">
          <h4 className="text-14 font-medium text-primary">Award pictures</h4>
          <span className="text-12 text-tertiary">
            {activeCount} active · showing up to {settings.award_display_count}
          </span>
        </div>
        {isAdmin && (
          <div className="mt-3 flex flex-wrap items-center gap-2 rounded-md border border-subtle p-3">
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Title (e.g. Golden trophy)"
              className="h-8 w-56"
            />
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/webp,image/gif"
              className="hidden"
              onChange={(e) => handleUpload(e.target.files?.[0])}
            />
            <Button
              variant="primary"
              prependIcon={<ImagePlus />}
              loading={isUploading}
              onClick={() => fileInputRef.current?.click()}
            >
              Upload picture
            </Button>
            <span className="text-12 text-tertiary">or</span>
            <Input
              value={imageUrl}
              onChange={(e) => setImageUrl(e.target.value)}
              placeholder="https://… image link"
              className="h-8 w-56"
            />
            <Button variant="secondary" prependIcon={<Link2 />} onClick={handleAddUrl} disabled={!imageUrl.trim()}>
              Add link
            </Button>
          </div>
        )}
        {!images ? (
          <Loader className="mt-3 grid grid-cols-3 gap-3">
            <Loader.Item height="120px" />
            <Loader.Item height="120px" />
            <Loader.Item height="120px" />
          </Loader>
        ) : images.length === 0 ? (
          <p className="mt-3 rounded-md border border-dashed border-subtle p-6 text-center text-13 text-tertiary">
            No award pictures yet. Upload trophies, badges or medals.
          </p>
        ) : (
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
            {images.map((image) => (
              <div
                key={image.id}
                className={cn("group relative rounded-md border border-subtle p-2", !image.is_active && "opacity-50")}
              >
                <div className="grid h-24 place-items-center rounded-sm bg-layer-1">
                  {image.display_url ? (
                    <img
                      src={getFileURL(image.display_url)}
                      alt={image.title}
                      className="max-h-20 max-w-full object-contain"
                    />
                  ) : (
                    <span className="text-12 text-tertiary">Uploading…</span>
                  )}
                </div>
                <div className="mt-2 flex items-center justify-between gap-1">
                  <span className="truncate text-12 text-secondary">{image.title}</span>
                  {isAdmin && (
                    <div className="flex items-center gap-1.5">
                      <ToggleSwitch
                        value={image.is_active}
                        size="sm"
                        onChange={() =>
                          updateAwardImage(workspaceSlug, image.id, { is_active: !image.is_active }).catch((error) =>
                            notifyError(error, "The picture could not be updated.")
                          )
                        }
                      />
                      <button
                        type="button"
                        aria-label="Delete picture"
                        className="text-tertiary hover:text-danger-primary"
                        onClick={() =>
                          deleteAwardImage(workspaceSlug, image.id).catch((error) =>
                            notifyError(error, "The picture could not be deleted.")
                          )
                        }
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
});
