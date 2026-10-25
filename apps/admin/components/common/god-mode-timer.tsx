import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Timer } from "lucide-react";
// plane internal packages
import { API_BASE_URL } from "@plane/constants";
import { cn } from "@plane/utils";
// hooks
import { useUser } from "@/hooks/store";

type TAdminSession = { is_authenticated: boolean; expires_at?: string; server_time?: string };

const fetchSession = async (): Promise<TAdminSession> => {
  const response = await fetch(`${API_BASE_URL}/api/instances/admins/session/`, { credentials: "include" });
  if (!response.ok) return { is_authenticated: false };
  return (await response.json()) as TAdminSession;
};

const format = (seconds: number) => {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
};

/**
 * How long this Super Admin session has left. The end is fixed by the backend at sign-in and enforced there; this only
 * shows it, and once it has passed it checks with the backend, which sends the admin back to sign in.
 */
export const GodModeTimer = observer(function GodModeTimer() {
  const { fetchCurrentUser } = useUser();
  const { data } = useSWR("GOD_MODE_SESSION", fetchSession, { revalidateOnFocus: true, shouldRetryOnError: false });
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(interval);
  }, []);

  // the server's clock decides; correct for a browser clock that is off
  const skew = data?.server_time ? new Date(data.server_time).getTime() - Date.now() : 0;
  const endsAt = data?.expires_at ? new Date(data.expires_at).getTime() : null;
  const left = endsAt === null ? null : Math.max(0, Math.floor((endsAt - (now + skew)) / 1000));

  useEffect(() => {
    // over: the backend refuses the session now, so this signs the admin out of the app
    if (left === 0 || data?.is_authenticated === false) void fetchCurrentUser().catch(() => undefined);
  }, [left, data?.is_authenticated, fetchCurrentUser]);

  if (left === null) return null;
  const isEnding = left <= 120;
  return (
    <span
      role="timer"
      aria-live={isEnding ? "polite" : "off"}
      title="Super Admin sessions are short. When this runs out you sign in again."
      className={cn(
        "flex flex-shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-11 font-medium tabular-nums",
        isEnding ? "border-danger-subtle bg-danger-subtle text-danger-primary" : "border-subtle text-secondary"
      )}
    >
      <Timer className="h-3.5 w-3.5" />
      <span className="hidden sm:inline">Super Admin ends in</span> {format(left)}
    </span>
  );
});
