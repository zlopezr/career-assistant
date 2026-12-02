import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The built screens go into the Python app so the user only needs Python to run it.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../backend/app/static", emptyOutDir: true },
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
});
