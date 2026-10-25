import { useContext } from "react";
// mobx store
import { StoreContext } from "@/lib/store-context";
// types
import type { IProjectReleaseStore } from "@/store/project-release.store";

export const useProjectRelease = (): IProjectReleaseStore => {
  const context = useContext(StoreContext);
  if (context === undefined) throw new Error("useProjectRelease must be used within StoreProvider");
  return context.projectRelease;
};
