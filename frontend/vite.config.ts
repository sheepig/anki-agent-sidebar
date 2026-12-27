import { fileURLToPath } from "node:url";
import preact from "@preact/preset-vite";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

const fromRoot = (rel: string) => fileURLToPath(new URL(rel, import.meta.url));

export default defineConfig({
  plugins: [preact(), tailwindcss()],
  resolve: {
    alias: {
      "@": fromRoot("./src"),
    },
  },
  build: {
    outDir: fromRoot("../src/anki_agent_sidebar/web"),
    emptyOutDir: true,
    cssCodeSplit: false,
    sourcemap: false,
    target: "es2022",
    rollupOptions: {
      input: fromRoot("./src/main.tsx"),
      output: {
        format: "iife",
        name: "AnkiSidebarApp",
        inlineDynamicImports: true,
        entryFileNames: "sidebar.js",
        assetFileNames: (assetInfo) => {
          const names = assetInfo.names ?? (assetInfo.name ? [assetInfo.name] : []);
          if (names.some((name) => name.endsWith(".css"))) {
            return "sidebar.css";
          }
          return "assets/[name][extname]";
        },
      },
    },
  },
});
