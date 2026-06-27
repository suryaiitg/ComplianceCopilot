import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, proxy /api -> FastAPI on :8000 (stripping the /api prefix), matching
// the production nginx behaviour so the app code never changes between envs.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
