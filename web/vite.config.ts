import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// maplibre-gl 6 loads its worker relative to its own module (import.meta.url);
// Vite's dependency pre-bundling would move the module away from the worker file.
export default defineConfig({
  plugins: [react()],
  optimizeDeps: { exclude: ["maplibre-gl"] },
  // Playwright owns tests/; vitest runs unit tests next to the source.
  test: { include: ["src/**/*.test.ts"] },
});
