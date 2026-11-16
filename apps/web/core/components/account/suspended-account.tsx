import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { LogOut, ShieldOff } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
// components
import { EaglelionAuthShell } from "@/components/branding/auth-shell";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserSettings } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";

const listNames = (names: string[]) =>
  names.length <= 1 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;

/**
 * What someone suspended from every workspace they were in sees after signing in, instead of the page for creating a
 * workspace: who suspended them, what to do, and a way to sign out. Once an admin reactivates them they're sent on to
 * their workspace.
 */
export const SuspendedAccount = observer(function SuspendedAccount() {
  const router = useAppRouter();
  const { data: currentUser, signOut } = useUser();
  const { data: currentUserSettings } = useUserSettings();
  const { getWorkspaceRedirectionUrl } = useWorkspace();
  const [isSigningOut, setIsSigningOut] = useState(false);
  const suspendedFrom = currentUserSettings?.workspace?.suspended_from ?? [];
  const isSuspended = suspendedFrom.length > 0;

  useEffect(() => {
    if (currentUserSettings && !isSuspended) router.replace(getWorkspaceRedirectionUrl());
  }, [currentUserSettings, isSuspended, router, getWorkspaceRedirectionUrl]);

  const handleSignOut = async () => {
    setIsSigningOut(true);
    try {
      await signOut();
      router.push("/");
    } finally {
      setIsSigningOut(false);
    }
  };

  if (!isSuspended) return null;

  return (
    <EaglelionAuthShell
      topRight={
        <span className="flex items-center gap-3">
          {currentUser?.email}
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="flex items-center gap-1 hover:text-primary"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign out
          </button>
        </span>
      }
    >
      <div className="w-full max-w-[24rem] space-y-6">
        <div className="space-y-1.5 text-center">
          <p className="flex items-center justify-center gap-1.5 text-11 font-semibold tracking-[0.25em] text-[rgb(160,58,67)] uppercase">
            <ShieldOff className="h-3.5 w-3.5" /> Access suspended
          </p>
          <h1 className="text-[1.6rem] leading-tight font-bold tracking-tight text-primary">Your access is on hold</h1>
          <p className="text-14 text-secondary">
            An admin of <span className="font-semibold text-primary">{listNames(suspendedFrom)}</span> has suspended
            your account, so you can&apos;t open {suspendedFrom.length > 1 ? "them" : "it"} right now.
          </p>
        </div>
        <div className="space-y-2 rounded-xl border border-subtle bg-layer-1 p-4 text-13 text-secondary">
          <p className="font-medium text-primary">What you can do</p>
          <ul className="list-disc space-y-1 pl-5">
            <li>Ask your workspace admin or manager to reactivate your account.</li>
            <li>Once they do, sign in again and you&apos;ll go straight back to your work.</li>
          </ul>
        </div>
        <Button
          variant="secondary"
          size="lg"
          className="w-full"
          onClick={() => void handleSignOut()}
          loading={isSigningOut}
          prependIcon={<LogOut />}
        >
          Sign out
        </Button>
      </div>
    </EaglelionAuthShell>
  );
});
