// THE rule: the API answers 422 to any query parameter it doesn't know, so each endpoint only gets the
// filters it accepts. Every request goes through paramsFor(), so this table is the only place to change.
import type { paths } from "./schema";
import type { ApiPath } from "./client";

type QueryKey<P extends ApiPath> = keyof NonNullable<paths[P]["get"]["parameters"]["query"]> & string;

const SHARED = ["start_date", "end_date", "device", "channel"] as const;

// `satisfies` makes TypeScript check every name against the generated types: a parameter the backend
// doesn't have is a build error.
export const ACCEPTED_PARAMS = {
  "/api/v1/overview": [...SHARED],
  "/api/v1/funnel": [...SHARED],
  "/api/v1/cohorts": [...SHARED],
  "/api/v1/channels": [...SHARED],
  "/api/v1/products": [...SHARED, "category", "page", "page_size", "sort", "order"],
  "/api/v1/experiments/{experiment_id}": [],
  "/api/v1/metadata": [],
  "/api/v1/quality": [],
  "/api/v1/health/ready": [],
} satisfies { [P in ApiPath]: QueryKey<P>[] };

/** Keep only the parameters `path` accepts, and drop empty ones ("" means "no filter"). */
export function paramsFor(path: ApiPath, values: Record<string, string | undefined>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const key of ACCEPTED_PARAMS[path] as readonly string[]) {
    const value = values[key];
    if (value) out[key] = value;
  }
  return out;
}
