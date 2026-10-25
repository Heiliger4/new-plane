import { Outlet } from "react-router";
import type { Route } from "./+types/layout";

export default function ForcePasswordChangeLayout() {
  return <Outlet />;
}

export const meta: Route.MetaFunction = () => [{ title: "Change Password - Eaglelion" }];
