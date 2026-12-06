import { useEffect } from "react";
import { observer } from "mobx-react";
import { useRouter } from "next/navigation";
// components
import { LogoSpinner } from "@/components/common/logo-spinner";
// hooks
import { useUser } from "@/hooks/store/use-user";

/**
 * Published boards are not public. Someone who isn't logged in goes to the login page and comes back here after;
 * someone logged in who wasn't invited to the project is told so.
 */
export const BoardAccessGate = observer(function BoardAccessGate(props: { path: string }) {
  const { path } = props;
  const router = useRouter();
  const { data: currentUser, isAuthenticated, isInitializing } = useUser();
  const loggedIn = !!currentUser && isAuthenticated;

  useEffect(() => {
    if (!isInitializing && !loggedIn) router.replace(`/?next_path=${encodeURIComponent(path)}`);
  }, [isInitializing, loggedIn, path, router]);

  if (isInitializing || !loggedIn)
    return (
      <div className="flex h-screen min-h-[500px] w-full items-center justify-center bg-surface-1">
        <LogoSpinner />
      </div>
    );

  return (
    <div className="grid h-screen min-h-[500px] w-full place-items-center bg-surface-1 p-6 text-center">
      <div className="max-w-md">
        <h1 className="text-18 font-medium text-primary">You don&apos;t have access to this project</h1>
        <p className="mt-2 text-13 text-secondary">
          You&apos;re logged in as {currentUser?.email}. Ask the project&apos;s admin to invite you as a guest, then
          open the link again.
        </p>
      </div>
    </div>
  );
});
