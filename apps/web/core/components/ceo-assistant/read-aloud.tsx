import { useCallback, useEffect, useRef, useState } from "react";
import { LoaderCircle, Pause, Play, Square, Volume2 } from "lucide-react";
// services
import { ceoAssistantService } from "@/services/ceo-assistant.service";

export type TReadAloudStatus = "idle" | "loading" | "playing" | "paused";

export type TReadAloud = {
  /** false where the browser can't play the voice: the control isn't shown then */
  isSupported: boolean;
  messageId: string | null;
  status: TReadAloudStatus;
  error: { messageId: string; text: string } | null;
  /** why the browser's own voice is reading instead of Griffin's */
  notice: { messageId: string; text: string } | null;
  play: (messageId: string, text: string) => void;
  pause: () => void;
  resume: () => void;
  stop: () => void;
};

/** A moment of silence: played on the click itself so the browser lets the voice play once it's ready. */
const SILENCE = "data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAwF0AAIC7AAACABAAZGF0YQIAAAAAAA==";

/** `browser`: Gemini's voice couldn't read, so the browser's own speech is reading the rest. */
type TSession = { controller: AbortController; urls: string[]; mode: "gemini" | "browser" };

/** The rest of the answer as plain text, sent when Gemini's voice can't read it. */
type TVoiceUnavailable = { error?: string; fallback_parts?: string[] };

const ETHIOPIC = /[\u1200-\u137f]/;

const hasBrowserSpeech = () => typeof window !== "undefined" && "speechSynthesis" in window;

/** The browser's voices; Chrome loads them a moment after the page, so wait for them briefly. */
const browserVoices = () =>
  new Promise<SpeechSynthesisVoice[]>((resolve) => {
    const synth = window.speechSynthesis;
    if (synth.getVoices().length) {
      resolve(synth.getVoices());
      return;
    }
    const loaded = () => resolve(synth.getVoices());
    synth.addEventListener("voiceschanged", loaded, { once: true });
    window.setTimeout(loaded, 1500);
  });

/** Why the browser's own voice can't read: it has none, or none for Amharic. */
class BrowserVoiceMissing extends Error {}

/**
 * The browser's own voice reading `parts`, a line at a time (Chrome cuts off one long utterance). Amharic lines need
 * an Amharic voice, which most browsers don't have.
 */
const speakInBrowser = async (parts: string[], signal: AbortSignal) => {
  const synth = window.speechSynthesis;
  const voices = await browserVoices();
  const lines = parts.flatMap((part) => part.split("\n")).filter((line) => line.trim());
  const amharicVoice = voices.find((voice) => voice.lang.toLowerCase().startsWith("am"));
  if (!voices.length) throw new BrowserVoiceMissing("Your browser has no voice to read it instead.");
  if (!amharicVoice && lines.some((line) => ETHIOPIC.test(line)))
    throw new BrowserVoiceMissing("Your browser has no Amharic voice to read it instead.");
  if (signal.aborted) return;
  await new Promise<void>((resolve, reject) => {
    signal.addEventListener("abort", () => {
      synth.cancel();
      resolve();
    });
    synth.cancel();
    lines.forEach((line, index) => {
      const utterance = new SpeechSynthesisUtterance(line);
      if (ETHIOPIC.test(line) && amharicVoice) utterance.voice = amharicVoice;
      else utterance.lang = "en-US";
      if (index === lines.length - 1) utterance.addEventListener("end", () => resolve());
      utterance.addEventListener("error", (event) => {
        if (event.error !== "canceled" && event.error !== "interrupted") reject(new Error(event.error));
      });
      synth.speak(utterance);
    });
  });
};

/** How many parts are prepared ahead of the one playing. */
const LOOK_AHEAD = 2;

const audioURL = (audio: string, mimeType: string) => {
  const bytes = Uint8Array.from(window.atob(audio), (char) => char.charCodeAt(0));
  return URL.createObjectURL(new Blob([bytes], { type: mimeType }));
};

/** Plays the element's current source to its end; a stop (abort) ends the wait early. */
const playToEnd = (audio: HTMLAudioElement, signal: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const settle = (error?: Error) => {
      audio.removeEventListener("ended", done);
      audio.removeEventListener("error", failed);
      signal.removeEventListener("abort", done);
      if (error) reject(error);
      else resolve();
    };
    const done = () => settle();
    const failed = () => settle(new Error("The voice couldn't be played."));
    audio.addEventListener("ended", done);
    audio.addEventListener("error", failed);
    signal.addEventListener("abort", done);
    audio.play().catch(failed);
  });

/**
 * Griffin's voice: one answer at a time read aloud by the server (Gemini's text-to-speech), part by part, the next
 * part prepared while the one before plays; when Gemini's voice is out, the browser's own voice reads the rest.
 * Starting another answer, or leaving the page, stops the one playing.
 */
export function useReadAloud(workspaceSlug: string): TReadAloud {
  const [isSupported, setIsSupported] = useState(false);
  const [messageId, setMessageId] = useState<string | null>(null);
  const [status, setStatus] = useState<TReadAloudStatus>("idle");
  const [error, setError] = useState<TReadAloud["error"]>(null);
  const [notice, setNotice] = useState<TReadAloud["notice"]>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const sessionRef = useRef<TSession | null>(null);

  // checked after mount, so the server's render and the browser's agree
  useEffect(() => {
    setIsSupported(typeof window.Audio === "function" && new window.Audio().canPlayType("audio/wav") !== "");
  }, []);

  const end = useCallback((session: TSession | null) => {
    if (!session) return;
    session.controller.abort();
    if (session.mode === "browser") window.speechSynthesis.cancel();
    session.urls.forEach((url) => URL.revokeObjectURL(url));
    if (sessionRef.current === session) {
      sessionRef.current = null;
      const audio = audioRef.current;
      if (audio) {
        audio.pause();
        audio.removeAttribute("src");
      }
      setMessageId(null);
      setStatus("idle");
    }
  }, []);

  const stop = useCallback(() => end(sessionRef.current), [end]);

  const play = useCallback(
    (id: string, text: string) => {
      end(sessionRef.current);
      const audio = audioRef.current ?? new window.Audio();
      audioRef.current = audio;
      audio.src = SILENCE;
      audio.play().catch(() => {
        // only unlocks playback; nothing to hear
      });

      const session: TSession = { controller: new AbortController(), urls: [], mode: "gemini" };
      sessionRef.current = session;
      setMessageId(id);
      setStatus("loading");
      setError(null);
      setNotice(null);

      const fetchPart = async (part: number): Promise<{ url: string; parts: number }> => {
        const speech = await ceoAssistantService.speak(workspaceSlug, text, part, session.controller.signal);
        const url = audioURL(speech.audio, speech.mime_type);
        session.urls.push(url);
        return { url, parts: speech.parts };
      };

      // parts asked for so far; up to LOOK_AHEAD of them are prepared while one plays, as Gemini's time per part varies
      const requested = new Map<number, ReturnType<typeof fetchPart>>();
      const request = (part: number) => {
        let pending = requested.get(part);
        if (!pending) {
          pending = fetchPart(part);
          pending.catch(() => {
            // reported when it's awaited (a part past the end is never awaited)
          });
          requested.set(part, pending);
        }
        return pending;
      };

      // Gemini's voice is out (its free daily allowance is small): the browser's own voice reads the rest
      const readInBrowser = async (unavailable: TVoiceUnavailable) => {
        const parts = unavailable.fallback_parts;
        if (!parts?.length || !hasBrowserSpeech()) throw unavailable;
        session.mode = "browser";
        audio.removeAttribute("src");
        setStatus("playing");
        setNotice({
          messageId: id,
          text: `${unavailable.error ?? "Griffin's voice is busy."} Your browser's voice is reading instead.`,
        });
        try {
          await speakInBrowser(parts, session.controller.signal);
        } catch (reason) {
          setNotice(null);
          const why = reason instanceof BrowserVoiceMissing ? reason.message : "Your browser couldn't read it either.";
          throw { error: `${unavailable.error ?? "Griffin's voice is busy."} ${why}` };
        }
      };

      const playFrom = async (part: number): Promise<void> => {
        let ready: Awaited<ReturnType<typeof fetchPart>>;
        try {
          ready = await request(part);
        } catch (reason) {
          if (session.controller.signal.aborted) return;
          return readInBrowser(reason as TVoiceUnavailable);
        }
        if (session.controller.signal.aborted) return;
        for (let ahead = part + 1; ahead <= part + LOOK_AHEAD && ahead < ready.parts; ahead += 1) void request(ahead);
        audio.src = ready.url;
        setStatus("playing");
        await playToEnd(audio, session.controller.signal);
        if (session.controller.signal.aborted || part + 1 >= ready.parts) return;
        setStatus("loading");
        return playFrom(part + 1);
      };

      const playing = playFrom(0);
      // the second part is asked for straight away: most answers have one
      void request(1);
      playing
        .catch((reason: unknown) => {
          if (session.controller.signal.aborted) return;
          const message = (reason as { error?: string } | undefined)?.error;
          setError({ messageId: id, text: message ?? "Griffin couldn't read this aloud. Try again." });
        })
        .finally(() => end(session));
    },
    [end, workspaceSlug]
  );

  const pause = useCallback(() => {
    if (!sessionRef.current || status !== "playing") return;
    if (sessionRef.current.mode === "browser") window.speechSynthesis.pause();
    else audioRef.current?.pause();
    setStatus("paused");
  }, [status]);

  const resume = useCallback(() => {
    if (!sessionRef.current || status !== "paused") return;
    if (sessionRef.current.mode === "browser") window.speechSynthesis.resume();
    else audioRef.current?.play().catch(() => stop());
    setStatus("playing");
  }, [status, stop]);

  // leaving Griffin stops the voice
  useEffect(() => () => end(sessionRef.current), [end]);

  return { isSupported, messageId, status, error, notice, play, pause, resume, stop };
}

const BUTTON =
  "flex items-center gap-1.5 rounded-full px-2 py-1 text-11 text-tertiary transition-colors hover:bg-layer-1 hover:text-primary";

/** Read aloud, under one of Griffin's answers: play, then pause or resume, and stop. */
export function ReadAloudControls(props: { readAloud: TReadAloud; messageId: string; text: string }) {
  const { readAloud, messageId, text } = props;
  if (!readAloud.isSupported) return null;
  const isActive = readAloud.messageId === messageId;
  const status = isActive ? readAloud.status : "idle";
  const error = readAloud.error?.messageId === messageId ? readAloud.error.text : null;
  const notice = readAloud.notice?.messageId === messageId ? readAloud.notice.text : null;

  return (
    <div className="mt-2 flex flex-wrap items-center gap-1">
      {status === "idle" && (
        <button type="button" className={BUTTON} onClick={() => readAloud.play(messageId, text)}>
          <Volume2 className="h-3.5 w-3.5" /> Read aloud
        </button>
      )}
      {status === "loading" && (
        <span className="flex items-center gap-1.5 px-2 py-1 text-11 text-tertiary" role="status">
          <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> Preparing the voice…
        </span>
      )}
      {status === "playing" && (
        <button type="button" className={BUTTON} onClick={readAloud.pause}>
          <Pause className="h-3.5 w-3.5" /> Pause
        </button>
      )}
      {status === "paused" && (
        <button type="button" className={BUTTON} onClick={readAloud.resume}>
          <Play className="h-3.5 w-3.5" /> Resume
        </button>
      )}
      {status !== "idle" && (
        <button type="button" className={BUTTON} onClick={readAloud.stop}>
          <Square className="h-3 w-3" /> Stop
        </button>
      )}
      {error && <span className="px-2 text-11 text-danger-primary">{error}</span>}
      {notice && !error && <span className="px-2 text-11 text-tertiary">{notice}</span>}
    </div>
  );
}
