import { defineConfig } from "vite";
import { resolve } from "node:path";
export default defineConfig({
  optimizeDeps: { exclude: ["onnxruntime-web"] },
  server: { port: 5180 },
  build: {
    rollupOptions: {
      input: {
        main: resolve(__dirname, "index.html"),
        lab: resolve(__dirname, "lab.html"),
        login: resolve(__dirname, "login.html"),
        market: resolve(__dirname, "market.html"),
        offers: resolve(__dirname, "offers.html"),
        terms: resolve(__dirname, "terms.html"),
      },
    },
  },
});
