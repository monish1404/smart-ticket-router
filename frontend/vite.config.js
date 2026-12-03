// Vite is the tool that runs the React app while we develop (npm run dev)
// and bundles it into plain HTML/JS/CSS files for production (npm run build).
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "./",   // relative file paths, so the built site works at any address (e.g. /app/ on our backend)
  server: { port: 5173 },
});
