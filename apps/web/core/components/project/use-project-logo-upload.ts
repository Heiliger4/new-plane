import { useCallback } from "react";
// plane imports
import { EFileAssetType } from "@plane/types";
// services
import { FileService } from "@/services/file.service";

const fileService = new FileService();

/** Project logos are small .ico files. */
export const PROJECT_LOGO_ACCEPT = { extensions: [".ico"], label: "an .ico file", maxSizeKB: 256 };

/** Uploads a custom project logo and resolves to the image's URL, for the logo picker's "Image" tab. */
export const useProjectLogoUpload = (workspaceSlug: string | undefined) =>
  useCallback(
    async (file: File) => {
      if (!workspaceSlug) throw new Error("No workspace");
      // some systems leave the type of .ico files empty; the server expects the icon type
      const icon = file.type ? file : new File([file], file.name, { type: "image/x-icon" });
      const response = await fileService.uploadWorkspaceAsset(
        workspaceSlug,
        { entity_identifier: "", entity_type: EFileAssetType.PROJECT_LOGO },
        icon
      );
      return response.asset_url;
    },
    [workspaceSlug]
  );
