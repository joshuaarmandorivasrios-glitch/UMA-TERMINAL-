import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const localApi = {
  target: "http://127.0.0.1:4174",
  changeOrigin: false,
  secure: false
};

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    strictPort: true,
    proxy: { "/api": localApi }
  },
  preview: {
    host: "127.0.0.1",
    strictPort: true,
    proxy: { "/api": localApi }
  }
});
