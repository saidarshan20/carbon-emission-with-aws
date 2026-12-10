import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    port: mode === "demo" ? 5174 : mode === "aws-local" ? 5175 : 5173,
    strictPort: true,
    proxy: {
      "/api":
        process.env.CARBONIQ_API_TARGET ||
        (mode === "demo"
          ? "http://127.0.0.1:8001"
          : mode === "aws-local"
            ? "http://127.0.0.1:8002"
            : "http://127.0.0.1:8000"),
    },
  },
  preview: { port: 4173, strictPort: true },
  test: {
    include: ["src/**/*.test.{js,jsx}"],
    environment: "jsdom",
    setupFiles: ["./src/test-setup.js"],
  },
}));
