import { useCallback, useEffect, useRef, useState } from "react";
import { LoaderCircle, Mic, Square } from "lucide-react";
// plane imports
import { cn } from "@plane/utils";
// services
import { ceoAssistantService } from "@/services/ceo-assistant.service";

export type TVoiceQuestionStatus = "idle" | "recording" | "transcribing";

export type TVoiceQuestion = {
  /** false where the browser can't record: the microphone isn't shown then */
  isSupported: boolean;
  status: TVoiceQuestionStatus;
  seconds: number;
  error: string | null;
  start: () => void;
  stop: () => void;
};

/** A question is a few sentences; recording stops by itself after this. */
const MAX_SECONDS = 120;
// what the browser records in, best first (Chrome and Edge: webm; Firefox: ogg; Safari: mp4)
const MIME_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];

const isRecordingSupported = () =>
  typeof window.MediaRecorder === "function" && typeof navigator.mediaDevices?.getUserMedia === "function";

type TRecording = { recorder: MediaRecorder; stream: MediaStream; chunks: Blob[]; timer: number };

/**
 * Ask by speaking: the question is recorded, Griffin's models write it down (Amharic, English or both), and the text is
 * handed to `onText` to check and send like a typed one.
 */
export function useVoiceQuestion(workspaceSlug: string, onText: (text: string) => void): TVoiceQuestion {
  const [isSupported, setIsSupported] = useState(false);
  const [status, setStatus] = useState<TVoiceQuestionStatus>("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const recordingRef = useRef<TRecording | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const onTextRef = useRef(onText);
  onTextRef.current = onText;

  // checked after mount, so the server's render and the browser's agree
  useEffect(() => setIsSupported(isRecordingSupported()), []);

  const release = (recording: TRecording) => {
    window.clearInterval(recording.timer);
    recording.stream.getTracks().forEach((track) => track.stop());
    if (recordingRef.current === recording) recordingRef.current = null;
  };

  const writeDown = useCallback(
    async (audio: Blob) => {
      const controller = new AbortController();
      controllerRef.current = controller;
      setStatus("transcribing");
      try {
        const { text } = await ceoAssistantService.transcribe(workspaceSlug, audio, controller.signal);
        if (controller.signal.aborted) return;
        if (text.trim()) onTextRef.current(text.trim());
        else setError("I didn't catch that. Try again, a little closer to the microphone.");
      } catch (reason) {
        if (controller.signal.aborted) return;
        setError((reason as { error?: string } | undefined)?.error ?? "Griffin couldn't listen right now. Try again.");
      } finally {
        if (controllerRef.current === controller) {
          controllerRef.current = null;
          setStatus("idle");
        }
      }
    },
    [workspaceSlug]
  );

  const stop = useCallback(() => {
    const recording = recordingRef.current;
    if (recording && recording.recorder.state !== "inactive") recording.recorder.stop();
  }, []);

  const start = useCallback(async () => {
    if (recordingRef.current || controllerRef.current) return;
    setError(null);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError("Griffin can't hear you: allow the microphone for this site in the browser, then try again.");
      return;
    }
    const mimeType = MIME_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    const startedAt = Date.now();
    const recording: TRecording = {
      recorder,
      stream,
      chunks: [],
      timer: window.setInterval(() => {
        const elapsed = Math.floor((Date.now() - startedAt) / 1000);
        setSeconds(elapsed);
        if (elapsed >= MAX_SECONDS && recorder.state !== "inactive") recorder.stop();
      }, 250),
    };
    recordingRef.current = recording;
    recorder.addEventListener("dataavailable", (event) => {
      if (event.data.size) recording.chunks.push(event.data);
    });
    recorder.addEventListener("stop", () => {
      const isCurrent = recordingRef.current === recording;
      release(recording);
      if (!isCurrent) return;
      const audio = new Blob(recording.chunks, { type: recorder.mimeType || mimeType || "audio/webm" });
      if (audio.size) void writeDown(audio);
      else setStatus("idle");
    });
    setSeconds(0);
    setStatus("recording");
    recorder.start();
  }, [writeDown]);

  // leaving Griffin turns the microphone off and drops a question still being written down
  useEffect(
    () => () => {
      const recording = recordingRef.current;
      if (recording) {
        release(recording);
        if (recording.recorder.state !== "inactive") recording.recorder.stop();
      }
      controllerRef.current?.abort();
    },
    []
  );

  return { isSupported, status, seconds, error, start: () => void start(), stop };
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

/** The microphone in Griffin's composer: tap to speak, tap again to stop. */
export function VoiceQuestionButton(props: { voice: TVoiceQuestion; disabled?: boolean }) {
  const { voice, disabled } = props;
  if (!voice.isSupported) return null;

  if (voice.status === "recording")
    return (
      <button
        type="button"
        onClick={voice.stop}
        className="flex h-9 flex-shrink-0 items-center gap-1.5 rounded-xl bg-[rgba(239,68,68,0.12)] px-2.5 text-12 font-medium text-danger-primary"
        aria-label="Stop recording"
        title="Stop recording"
      >
        <span className="h-2 w-2 animate-pulse rounded-full bg-[rgb(239,68,68)]" />
        {clock(voice.seconds)}
        <Square className="h-3 w-3 fill-current" />
      </button>
    );

  return (
    <button
      type="button"
      onClick={voice.start}
      disabled={disabled || voice.status === "transcribing"}
      className={cn(
        "grid h-9 w-9 flex-shrink-0 place-items-center rounded-xl text-tertiary transition-colors hover:bg-layer-1 hover:text-primary disabled:opacity-50",
        voice.status === "transcribing" && "text-primary"
      )}
      aria-label={voice.status === "transcribing" ? "Writing down your question" : "Ask by voice"}
      title={voice.status === "transcribing" ? "Writing down your question…" : "Ask by voice, in Amharic or English"}
    >
      {voice.status === "transcribing" ? (
        <LoaderCircle className="h-4 w-4 animate-spin" />
      ) : (
        <Mic className="h-4 w-4" />
      )}
    </button>
  );
}
