import { Outlet } from "react-router";
// wrappers
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";
import type { Route } from "./+types/layout";

export const meta: Route.MetaFunction = () => [
  { title: "Shared page - Eaglelion" },
  // opened through a link, but only by members and guests of the project who are logged in
  { name: "robots", content: "noindex, nofollow" },
];

export default function PublicProjectPageLayout() {
  // not public: whoever opens the link logs in first and comes back here
  return (
    <AuthenticationWrapper>
      <Outlet />
    </AuthenticationWrapper>
  );
}
