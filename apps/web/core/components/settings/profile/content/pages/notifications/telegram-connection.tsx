import { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { CheckCircle2, Send } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { renderFormattedDate } from "@plane/utils";
import { useConfirm } from "@/components/common/confirm-dialog";
// services
import type { TTelegramLink } from "@/services/telegram.service";
import { TELEGRAM_STATUS_LABELS, telegramService } from "@/services/telegram.service";

const KEY = "CURRENT_USER_TELEGRAM";

type TApiError = { error?: string } | undefined;

/**
 * Connect Telegram to get mentions there. Connecting opens the bot in Telegram with a single-use link; once Start is
 * pressed there, this card sees the connection (it checks every few seconds while waiting).
 */
export function TelegramConnectionCard() {
  const [pending, setPending] = useState<TTelegramLink | undefined>(undefined);
  const [isBusy, setIsBusy] = useState(false);
  const wasConnected = useRef<boolean | undefined>(undefined);
  const { confirm, dialog } = useConfirm();
  const { data, mutate } = useSWR(KEY, () => telegramService.mine(), {
    // while a link is open, look for the connection every 3 seconds
    refreshInterval: pending ? 3000 : 0,
  });

  const isConnected = data?.status === "connected";

  useEffect(() => {
    if (!data) return;
    if (pending && isConnected && wasConnected.current === false) {
      setPending(undefined);
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Telegram connected",
        message: `You'll get your mentions in Telegram${data.telegram_username ? ` as @${data.telegram_username}` : ""}.`,
      });
    }
    if (pending && new Date(pending.expires_at).getTime() < Date.now()) setPending(undefined);
    wasConnected.current = isConnected;
  }, [data, isConnected, pending]);

  if (!data) return null;

  const connect = async () => {
    setIsBusy(true);
    try {
      const link = await telegramService.createLink();
      setPending(link);
      window.open(link.link, "_blank", "noopener,noreferrer");
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Couldn't start connecting",
        message: (error as TApiError)?.error ?? "Try again in a moment.",
      });
    } finally {
      setIsBusy(false);
    }
  };

  const disconnect = async () => {
    const confirmed = await confirm({
      title: "Disconnect Telegram?",
      content: "You'll stop getting Eaglelion notifications in Telegram. You can connect again at any time.",
      confirmText: "Disconnect",
    });
    if (!confirmed) return;
    setIsBusy(true);
    try {
      await telegramService.disconnectMine();
      await mutate();
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Telegram disconnected",
        message: "Mentions no longer go to Telegram.",
      });
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not disconnected", message: "Telegram could not be disconnected." });
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div className="mt-5 rounded-lg border border-subtle bg-layer-1 p-4">
      {dialog}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-[#229ED9]/15 text-[#229ED9]">
            <Send className="size-4" />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-14 font-medium text-primary">Telegram</span>
              <span
                className={`rounded-full px-2 py-0.5 text-11 font-medium ${
                  isConnected ? "bg-success-subtle text-success-primary" : "bg-layer-3 text-secondary"
                }`}
              >
                {TELEGRAM_STATUS_LABELS[data.status]}
              </span>
            </div>
            <p className="mt-1 text-12 text-secondary">
              {isConnected ? (
                <>
                  Mentions are sent to {data.telegram_username ? <b>@{data.telegram_username}</b> : "your Telegram"}
                  {data.connected_at && <> since {renderFormattedDate(data.connected_at)}</>}.
                </>
              ) : data.status === "disconnected_by_admin" ? (
                <>
                  An administrator disconnected Telegram
                  {data.disconnected_at && <> on {renderFormattedDate(data.disconnected_at)}</>}. You can connect again.
                </>
              ) : (
                "Get a Telegram message whenever someone mentions you in Eaglelion."
              )}
            </p>
          </div>
        </div>
        {!data.configured ? (
          <span className="text-12 text-tertiary">Telegram isn&apos;t set up on this instance yet.</span>
        ) : isConnected ? (
          <Button variant="error-outline" size="sm" onClick={() => void disconnect()} disabled={isBusy}>
            Disconnect Telegram
          </Button>
        ) : pending ? (
          // a link is already open: reopen it rather than start another
          <Button
            variant="secondary"
            size="sm"
            onClick={() => window.open(pending.link, "_blank", "noopener,noreferrer")}
          >
            Waiting for Start… Reopen
          </Button>
        ) : (
          <Button variant="primary" size="sm" onClick={() => void connect()} disabled={isBusy}>
            {isBusy ? "Opening…" : "Connect to Telegram"}
          </Button>
        )}
      </div>
      {pending && !isConnected && (
        <div className="mt-3 flex flex-wrap items-center gap-2 rounded-md bg-layer-2 px-3 py-2 text-12 text-secondary">
          <CheckCircle2 className="size-3.5 text-accent-primary" />
          In Telegram, press <b>Start</b> in the chat with @{data.bot_username}. Waiting…
          <a className="font-medium text-accent-primary underline" href={pending.link} target="_blank" rel="noreferrer">
            Open Telegram
          </a>
          <span className="text-tertiary">
            (the link works once, until {new Date(pending.expires_at).toLocaleTimeString([], { timeStyle: "short" })})
          </span>
        </div>
      )}
    </div>
  );
}
