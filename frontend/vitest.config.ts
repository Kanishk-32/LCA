import { defineConfig } from "vitest/config";

// Unit tests only: they run in Node, without a DOM and without the Vite plugins
// the app build needs, so they stay fast enough to run on every push.
export default defineConfig({
  test: {
    include: ["src/**/*.test.ts"],
    environment: "node",
    reporters: ["default"],
  },
});
