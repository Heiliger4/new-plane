/**
 * The emails that signed in on this browser, most recent first, so the sign-in page can offer them again. Kept in
 * this browser only (localStorage), never sent anywhere; each can be forgotten from the sign-in page.
 */
const STORAGE_KEY = "recent_sign_in_emails";
const MAX_EMAILS = 5;

export const getRecentEmails = (): string[] => {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]");
    return Array.isArray(saved)
      ? saved.filter((email): email is string => typeof email === "string").slice(0, MAX_EMAILS)
      : [];
  } catch {
    return [];
  }
};

const save = (emails: string[]) => {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(emails.slice(0, MAX_EMAILS)));
  } catch {
    // storage blocked or full: the sign-in page just offers nothing
  }
};

export const rememberEmail = (email: string | undefined) => {
  const normalized = email?.trim().toLowerCase();
  if (!normalized) return;
  save([normalized, ...getRecentEmails().filter((saved) => saved !== normalized)]);
};

export const forgetEmail = (email: string) => {
  save(getRecentEmails().filter((saved) => saved !== email));
};

/** The remembered emails that match what's typed so far (all of them while the field is empty). */
export const suggestEmails = (recent: string[], typed: string): string[] => {
  const query = typed.trim().toLowerCase();
  return recent.filter((email) => email !== query && email.includes(query));
};
