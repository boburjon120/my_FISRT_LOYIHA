import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development (and `vite preview`), /api is proxied to the FastAPI backend.
const proxy = { "/api": { target: process.env.VITE_DEV_API ?? "http://localhost:8000", changeOrigin: true } };

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy,
  },
  preview: { host: true, port: 4173, proxy },
  build: { target: "es2019", sourcemap: false, chunkSizeWarningLimit: 600 },
});
