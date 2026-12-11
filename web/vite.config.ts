import { defineConfig } from "vite";
export default defineConfig({
  optimizeDeps: { exclude: ["onnxruntime-web"] },
  server: { port: 5180 },
});
