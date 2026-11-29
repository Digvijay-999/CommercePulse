import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { ApiError } from "./api/client";
import { App } from "./App";
import { Channels } from "./pages/Channels";
import { Cohorts } from "./pages/Cohorts";
import { Experiment } from "./pages/Experiment";
import { Funnel } from "./pages/Funnel";
import { Overview } from "./pages/Overview";
import { Products } from "./pages/Products";
import { Quality } from "./pages/Quality";
import "./index.css";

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
