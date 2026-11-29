// Global filters: date range, device, channel. Changing one rewrites the URL; every view reads the URL.
import { useApi } from "../api/useApi";
import { DateField } from "./DateField";
import { useUrlParams } from "../lib/filters";

export function FilterBar() {
  const meta = useApi("/api/v1/metadata");
  const { get, set } = useUrlParams();
  if (!meta.data) return null; // the header already shows loading / errors for /metadata
  const { coverage_start, coverage_end, allowed_values } = meta.data;
  const start = get("start_date") || coverage_start;
  const end = get("end_date") || coverage_end;

  return (
    <form className="filters" aria-label="Filters" onSubmit={(e) => e.preventDefault()}>
      {/* start can't pass end and end can't precede start, so the API never sees start > end */}
      <DateField label="Start date" value={start} min={coverage_start} max={end}
        onCommit={(v) => set({ start_date: v === coverage_start ? "" : v })} />
      <DateField label="End date" value={end} min={start} max={coverage_end}
        onCommit={(v) => set({ end_date: v === coverage_end ? "" : v })} />
      <label>
        Device
        <select value={get("device")} onChange={(e) => set({ device: e.target.value })}>
          <option value="">All devices</option>
          {allowed_values.devices.map((d) => <option key={d}>{d}</option>)}
        </select>
      </label>
      <label>
        Channel
        <select value={get("channel")} onChange={(e) => set({ channel: e.target.value })}>
          <option value="">All channels</option>
          {allowed_values.channels.map((c) => <option key={c}>{c}</option>)}
        </select>
      </label>
      <button type="button" onClick={() => set({ start_date: "", end_date: "", device: "", channel: "", category: "" })}>
        Reset filters
      </button>
    </form>
  );
}
