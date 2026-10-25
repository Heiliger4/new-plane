import { useContext } from "react";
// mobx store
import { StoreContext } from "@/lib/store-context";
// types
import type { IProjectTeamspaceStore } from "@/store/project-teamspace.store";

export const useProjectTeamspace = (): IProjectTeamspaceStore => {
  const context = useContext(StoreContext);
  if (context === undefined) throw new Error("useProjectTeamspace must be used within StoreProvider");
  return context.projectTeamspace;
};
