// A date input that only writes valid dates to the URL. While you type, the browser sends half-typed dates
// (year 0002, 0020, …) or dates outside the data; those stay in the box (marked invalid) instead of being
// sent to the API, which would answer 422. Leaving the box puts back the last valid date.
import { useState } from "react";

type Props = { label: string; value: string; min: string; max: string; onCommit: (value: string) => void };

/** ISO dates (YYYY-MM-DD) compare correctly as text. */
export const isDateInRange = (v: string, min: string, max: string) => /^\d{4}-\d{2}-\d{2}$/.test(v) && v >= min && v <= max;

export function DateField({ label, value, min, max, onCommit }: Props) {
  const [draft, setDraft] = useState(value);
  const [shown, setShown] = useState(value);
  if (value !== shown) {
    // the URL changed from outside (Reset, back button): show the new value
    setShown(value);
    setDraft(value);
  }
  return (
    <label>
      {label}
      <input type="date" value={draft} min={min} max={max} aria-invalid={draft !== value}
        onChange={(e) => {
          setDraft(e.target.value);
          if (isDateInRange(e.target.value, min, max)) onCommit(e.target.value);
        }}
        onBlur={() => setDraft(value)} />
    </label>
  );
}
