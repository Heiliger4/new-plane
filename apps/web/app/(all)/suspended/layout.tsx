import { Outlet } from "react-router";
import type { Route } from "./+types/layout";

export default function SuspendedLayout() {
  return <Outlet />;
}

export const meta: Route.MetaFunction = () => [{ title: "Access suspended - Eaglelion" }];
