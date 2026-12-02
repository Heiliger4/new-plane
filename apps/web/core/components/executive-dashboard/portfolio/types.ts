/** Where the Overview's widgets lead. */
export type TPortfolioActions = {
  openProject: (projectId: string) => void;
  openProjects: () => void;
  openPeople: () => void;
  openOverdue: () => void;
  openOnHold: () => void;
  openApprovals: () => void;
  openInvites: () => void;
};
