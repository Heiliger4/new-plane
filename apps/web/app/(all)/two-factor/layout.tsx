import { Outlet } from "react-router";
import type { Route } from "./+types/layout";

export default function TwoFactorLayout() {
  return <Outlet />;
}

export const meta: Route.MetaFunction = () => [{ title: "Two-factor authentication - Eaglelion" }];
