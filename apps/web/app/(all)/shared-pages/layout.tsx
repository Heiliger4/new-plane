import { Outlet } from "react-router";
import type { Route } from "./+types/layout";

export const meta: Route.MetaFunction = () => [
  { title: "Shared page - Eaglelion" },
  // shared through an unguessable link; keep it out of search engines
  { name: "robots", content: "noindex, nofollow" },
];

export default function PublicProjectPageLayout() {
  return <Outlet />;
}
