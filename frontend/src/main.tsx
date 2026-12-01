import { lazy, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { ApiError } from "./api/client";
import { App } from "./App";
import "./index.css";

// Each page is its own chunk, downloaded the first time it is opened (keeps the first load small).
const Channels = lazy(() => import("./pages/Channels").then((m) => ({ default: m.Channels })));
const Cohorts = lazy(() => import("./pages/Cohorts").then((m) => ({ default: m.Cohorts })));
const Experiment = lazy(() => import("./pages/Experiment").then((m) => ({ default: m.Experiment })));
const Funnel = lazy(() => import("./pages/Funnel").then((m) => ({ default: m.Funnel })));
const Overview = lazy(() => import("./pages/Overview").then((m) => ({ default: m.Overview })));
const Products = lazy(() => import("./pages/Products").then((m) => ({ default: m.Products })));
const Quality = lazy(() => import("./pages/Quality").then((m) => ({ default: m.Quality })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000, // the warehouse only changes on a refresh: reuse answers for a minute
      // A 4xx (bad filter) will fail the same way again, so only retry network errors and 5xx.
      retry: (failures, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && failures < 2,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<App />}>
            <Route index element={<Overview />} />
            <Route path="funnel" element={<Funnel />} />
            <Route path="cohorts" element={<Cohorts />} />
            <Route path="products" element={<Products />} />
            <Route path="channels" element={<Channels />} />
            <Route path="quality" element={<Quality />} />
            <Route path="experiment" element={<Experiment />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
