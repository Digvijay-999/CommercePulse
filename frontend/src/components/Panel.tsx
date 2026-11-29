// Every chart and table sits in a Panel: one title, its unit, and the same loading / error / empty states
// everywhere. `children` is a function that only runs once the data is there, so pages never touch undefined data.
import { useId, type ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { ApiError } from "../api/client";

type Props<T> = {
  title: string;
  unit?: string;
  query: UseQueryResult<T>;
  isEmpty?: (data: T) => boolean;
  children: (data: T) => ReactNode;
};

export function Panel<T>({ title, unit, query, isEmpty, children }: Props<T>) {
  const id = useId();
  return (
    <section className={query.isPlaceholderData ? "panel updating" : "panel"} aria-labelledby={id}
      aria-busy={query.isPlaceholderData}>
      <div className="panel-head">
        <h2 id={id}>{title}</h2>
        {unit && <span className="unit">{unit}</span>}
      </div>
      {query.isPending ? (
        <p className="state" role="status">Loading…</p>
      ) : query.isError ? (
        <ErrorState error={query.error} />
      ) : isEmpty?.(query.data) ? (
        <p className="state">No data for these filters. Try a wider date range or remove a filter.</p>
      ) : (
        children(query.data)
      )}
    </section>
  );
}

export function ErrorState({ error }: { error: Error }) {
  const detail = error instanceof ApiError ? error.detail : "";
  return (
    <div className="state error" role="alert">
      <p>{error.message}</p>
      {detail && <p className="detail">{detail}</p>}
    </div>
  );
}
