import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Tauri expects a fixed port — strictPort makes failures loud.
export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: {
    port: 5173,
    strictPort: true,
  },
});
