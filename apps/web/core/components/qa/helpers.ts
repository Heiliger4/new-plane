import { TOAST_TYPE, setToast } from "@plane/propel/toast";

/** The first readable message in an API error: {"error": "..."} or {"field": ["..."]}. */
export const qaErrorMessage = (error: unknown, fallback = "Something went wrong. Please try again."): string => {
  if (!error || typeof error !== "object") return fallback;
  const data = error as Record<string, unknown>;
  if (typeof data.error === "string") return data.error;
  if (typeof data.detail === "string") return data.detail;
  for (const value of Object.values(data)) {
    if (typeof value === "string") return value;
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
    if (value && typeof value === "object") {
      const nested = qaErrorMessage(value, "");
      if (nested) return nested;
    }
  }
  return fallback;
};

export const qaToastError = (error: unknown, title = "Not saved") =>
  setToast({ type: TOAST_TYPE.ERROR, title, message: qaErrorMessage(error) });

export const qaToastSuccess = (title: string, message?: string) =>
  setToast({ type: TOAST_TYPE.SUCCESS, title, message });

export const inputClass =
  "w-full rounded-md border border-subtle bg-surface-1 px-2.5 py-1.5 text-13 text-primary placeholder:text-placeholder focus:border-accent-strong focus:outline-none";

export const labelClass = "mb-1 block text-12 font-medium text-secondary";

/** Save a downloaded file in the browser. */
export const saveBlob = (blob: Blob, filename: string) => {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

/** A file name made of the parts, safe on every system. */
export const fileName = (...parts: (string | undefined)[]) =>
  `${parts
    .filter(Boolean)
    .join(" - ")
    .replace(/[\\/:*?"<>|]+/g, " ")
    .trim()}.xlsx`;
