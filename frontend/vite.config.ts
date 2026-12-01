import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true }, // the API's CORS only allows http://localhost:5173
  build: {
    rolldownOptions: {
      output: {
        // Libraries in their own long-lived chunks: charts (Recharts + its d3 helpers) and React itself.
        codeSplitting: {
          groups: [
            { name: "charts", test: /node_modules[\/](recharts|react-redux|d3-|victory-vendor|@reduxjs|redux|immer|reselect)/ },
            { name: "react", test: /node_modules[\/](react|react-dom|scheduler|react-router|@tanstack)[\/]/ },
          ],
        },
      },
    },
  },
  test: { environment: "jsdom", setupFiles: ["src/test/setup.ts"] },
});
