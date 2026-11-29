// Filters live in the URL (?start_date=2026-06-01&device=mobile), not in React state, so copying the link
// shares the exact view, and the back button undoes a filter change.
import { useSearchParams } from "react-router";

export const GLOBAL_KEYS = ["start_date", "end_date", "device", "channel"] as const;

/** Read one URL parameter ("" when missing) and change several at once. */
export function useUrlParams() {
  const [search, setSearch] = useSearchParams();
  const get = (key: string) => search.get(key) ?? "";
  const set = (changes: Record<string, string>) =>
    setSearch((prev) => {
      const next = new URLSearchParams(prev);
      for (const [key, value] of Object.entries(changes)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      if (!("page" in changes)) next.delete("page"); // new filters: back to page 1 of the product table
      return next;
    });
  return { search, get, set };
}

/** "?start_date=...&device=..." with only the global filters, for links to other pages. */
export function globalSearch(search: URLSearchParams): string {
  const kept = new URLSearchParams();
  for (const key of GLOBAL_KEYS) {
    const value = search.get(key);
    if (value) kept.set(key, value);
  }
  const text = kept.toString();
  return text ? `?${text}` : "";
}
