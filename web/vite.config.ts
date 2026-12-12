import { defineConfig, loadEnv, type Connect, type Plugin } from "vite";
import { resolve } from "node:path";
import { POST } from "./api/notify";

/** serves api/notify.ts in `npm run dev` and `preview`; on Vercel the api/ folder is served by Vercel itself */
function notifyApi(): Plugin {
  const handle: Connect.NextHandleFunction = async (req, res) => {
    if (req.method !== "POST") { res.statusCode = 405; return res.end(); }
    let body = "";
    for await (const chunk of req) if ((body += chunk).length > 8000) break;
    const headers = new Headers();
    for (const [k, v] of Object.entries(req.headers)) if (typeof v === "string" && !k.startsWith(":")) headers.set(k, v);
    const out = await POST(new Request(`http://${req.headers.host}/api/notify`, { method: "POST", headers, body }));
    res.statusCode = out.status;
    res.setHeader("content-type", "application/json");
    res.end(await out.text());
  };
  return {
    name: "notify-api",
    configureServer: (s) => { s.middlewares.use("/api/notify", handle); },
    configurePreviewServer: (s) => { s.middlewares.use("/api/notify", handle); },
  };
}

export default defineConfig(({ mode }) => {
  // server-only secrets from .env.local; without the VITE_ prefix they are never put in the pages
  Object.assign(process.env, loadEnv(mode, __dirname, "TELEGRAM_"));
  return {
  plugins: [notifyApi()],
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
  };
});
