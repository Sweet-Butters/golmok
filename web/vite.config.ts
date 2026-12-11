import { defineConfig } from "vite";

// base "./" keeps the build portable (Vercel root, sub-path, or file preview).
export default defineConfig({
  base: "./",
  build: { outDir: "dist", chunkSizeWarningLimit: 1200 },
});
