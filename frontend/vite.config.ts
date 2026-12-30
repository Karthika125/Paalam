import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: false,
    proxy: {
      // Optional same-origin dev proxy if VITE_API_BASE_URL is left empty
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
