import React from "react";
import { Link } from "react-router";
import { EaglelionLockup } from "@/components/common/eaglelion-lockup";

export function AuthHeader() {
  return (
    <div className="sticky top-0 flex w-full flex-shrink-0 items-center justify-between gap-6">
      <Link to="/">
        <EaglelionLockup />
      </Link>
    </div>
  );
}
