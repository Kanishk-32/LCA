import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/app-dist/",
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: path.resolve(__dirname, "../public/app-dist"),
    emptyOutDir: true,
    manifest: true,
    cssCodeSplit: false,
    rollupOptions: {
      input: {
        whyEcolens: path.resolve(__dirname, "src/entries/whyEcolens.tsx"),
        workspaceAgent: path.resolve(__dirname, "src/entries/workspaceAgent.tsx"),
        workspaceResults: path.resolve(__dirname, "src/entries/workspaceResults.tsx"),
        workspaceCanvasHud: path.resolve(__dirname, "src/entries/workspaceCanvasHud.tsx"),
        workspaceDatabases: path.resolve(__dirname, "src/entries/workspaceDatabases.tsx"),
        workspaceSidebars: path.resolve(__dirname, "src/entries/workspaceSidebars.tsx"),
        landingPage: path.resolve(__dirname, "src/entries/landingPage.tsx"),
        productPage: path.resolve(__dirname, "src/entries/productPage.tsx"),
        howItWorksPage: path.resolve(__dirname, "src/entries/howItWorksPage.tsx"),
        useCasesPage: path.resolve(__dirname, "src/entries/useCasesPage.tsx"),
        structuresPage: path.resolve(__dirname, "src/entries/structuresPage.tsx"),
        examplesPage: path.resolve(__dirname, "src/entries/examplesPage.tsx"),
        methodologyPage: path.resolve(__dirname, "src/entries/methodologyPage.tsx"),
        learnPage: path.resolve(__dirname, "src/entries/learnPage.tsx"),
        desktopPage: path.resolve(__dirname, "src/entries/desktopPage.tsx"),
      },
      output: {
        entryFileNames: "assets/[name].js",
        chunkFileNames: "assets/[name]-[hash].js",
        assetFileNames: "assets/[name][extname]",
        manualChunks(id) {
          if (id.includes("node_modules")) {
            if (id.includes("recharts") || id.includes("d3-")) {
              return "vendor-charts";
            }
            if (
              id.includes("/react/") ||
              id.includes("/react-dom/") ||
              id.includes("/scheduler/") ||
              id.includes("lucide-react") ||
              id.includes("framer-motion") ||
              id.includes("/motion/") ||
              id.includes("motion-dom") ||
              id.includes("motion-utils")
            ) {
              return "vendor-ui";
            }
          }
          return undefined;
        },
      },
    },
  },
});
