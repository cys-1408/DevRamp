// Shared utility helpers.

/** Join class names, filtering out falsy values. */
export function cn(...classes: (string | undefined | null | false)[]): string {
  return classes.filter(Boolean).join(' ');
}

/** Format a number with locale-aware thousand separators. */
export function formatNumber(n: number): string {
  return n.toLocaleString();
}

/** Truncate a string to maxLen characters, appending "…" if needed. */
export function truncate(s: string, maxLen: number): string {
  return s.length <= maxLen ? s : s.slice(0, maxLen) + '…';
}

/** Capitalise the first letter of a string. */
export function capitalise(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}
