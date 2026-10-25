import type { ComponentType, CSSProperties } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// hooks
import { useProject } from "@/hooks/store/use-project";
// local imports
import { BrandedPageHero } from "./page-hero";

type Props = {
  /** the section of the project, as it's named in the sidebar */
  title: string;
  icon: ComponentType<{ className?: string; style?: CSSProperties }>;
  art?: "eagle" | "lion";
};

/** The slim Eaglelion band at the top of a project's pages (work items, sprints, modules...), naming the project. */
export const ProjectPageHero = observer(function ProjectPageHero(props: Props) {
  const { title, icon, art } = props;
  const { projectId } = useParams();
  const { getProjectById } = useProject();
  const project = projectId ? getProjectById(projectId.toString()) : undefined;

  return (
    <BrandedPageHero
      compact
      title={title}
      subtitle={project ? `${project.name} · ${project.identifier}` : undefined}
      icon={icon}
      art={art}
    />
  );
});
