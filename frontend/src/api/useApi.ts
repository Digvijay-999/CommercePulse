import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import { apiGet, type ApiPath } from "./client";
import { paramsFor } from "./params";

/** Fetch `path` with the filters from the URL that this endpoint accepts. The query key holds the exact
 *  parameters, so changing a filter refetches, and going back to an earlier filter is served from the cache. */
export function useApi<P extends ApiPath>(path: P, pathParams: Record<string, string> = {}) {
  const [search] = useSearchParams();
  const params = paramsFor(path, Object.fromEntries(search));
  return useQuery({
    queryKey: [path, params, pathParams],
    queryFn: () => apiGet(path, params, pathParams),
  });
}
