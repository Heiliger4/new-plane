/** 37800 -> "10h 30m" */
export const formatDuration = (seconds: number | null | undefined): string => {
  if (seconds === null || seconds === undefined) return "Not set";
  const totalMinutes = Math.round(Math.max(0, seconds) / 60);
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return `${hours}h ${minutes.toString().padStart(2, "0")}m`;
};

/** Hours and minutes to seconds; returns null when both are empty. */
export const toSeconds = (hours: string, minutes: string): number | null => {
  if (hours.trim() === "" && minutes.trim() === "") return null;
  const h = Number(hours || 0);
  const m = Number(minutes || 0);
  if (!Number.isFinite(h) || !Number.isFinite(m) || h < 0 || m < 0) return null;
  return Math.round(h * 3600 + m * 60);
};

export const splitDuration = (seconds: number | null | undefined): { hours: string; minutes: string } => {
  if (seconds === null || seconds === undefined) return { hours: "", minutes: "" };
  return { hours: Math.floor(seconds / 3600).toString(), minutes: Math.round((seconds % 3600) / 60).toString() };
};

export const formatScore = (score: string | number | null | undefined): string => {
  if (score === null || score === undefined || score === "") return "—";
  return `${Math.round(Number(score))}%`;
};

export const formatMonth = (isoDate: string): string =>
  new Date(`${isoDate}T00:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" });

export const getErrorMessage = (error: unknown, fallback: string): string => {
  if (!error || typeof error !== "object") return fallback;
  const data = error as Record<string, unknown>;
  if (typeof data.error === "string") return data.error;
  if (typeof data.detail === "string") return data.detail;
  const first = Object.values(data)[0];
  if (Array.isArray(first) && typeof first[0] === "string") return first[0];
  if (typeof first === "string") return first;
  return fallback;
};
