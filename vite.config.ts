import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA } from "vite-plugin-pwa";
import { multilangSeoPlugin } from "./scripts/vite-plugin-multilang-seo.ts";

function normalizeBasePath(raw?: string): string {
  if (!raw || raw === "." || raw === "./") return "/";
  const withLead = raw.startsWith("/") ? raw : `/${raw}`;
  return withLead.endsWith("/") ? withLead : `${withLead}/`;
}

const basePath = normalizeBasePath(process.env.VITE_BASE_PATH ?? "/");

export default defineConfig({
  base: basePath,
  plugins: [
    tailwindcss(),
    svelte(),
    multilangSeoPlugin(),
    VitePWA({
      registerType: "prompt",
      includeAssets: [
        "icons/icon.svg",
        "icons/icon-maskable.svg",
      ],
      manifest: {
        name: "UmaCompatCalc - ウマ娘 継承相性探索",
        short_name: "UmaCompatCalc",
        description: "ウマ娘 継承ツリーの厳密最良優先・高速相性探索 PWA",
        theme_color: "#00838f",
        background_color: "#0f172a",
        display: "standalone",
        scope: basePath,
        start_url: basePath,
        lang: "ja",
        icons: [
          {
            src: `${basePath}icons/icon.svg`,
            sizes: "any",
            type: "image/svg+xml",
            purpose: "any",
          },
          {
            src: `${basePath}icons/icon-maskable.svg`,
            sizes: "any",
            type: "image/svg+xml",
            purpose: "maskable",
          },
        ],
      },
      workbox: {
        // Note: icons/* are listed in includeAssets above, while data/* are served via
        // NetworkFirst runtimeCaching (plus IndexedDB fallback) so fresh Source.kt updates
        // are not shadowed by precacheAndRoute before a Service Worker reload.
        globPatterns: ["**/*.{js,css,html,woff2}"],
        navigateFallback: `${basePath}index.html`,
        navigateFallbackDenylist: [
          new RegExp(`^${basePath.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}data/`),
          /\/sitemap\.xml$/,
          /\/robots\.txt$/,
        ],
        runtimeCaching: [
          {
            urlPattern: /\/data\/(version\.json|source\.kt)$/,
            handler: "NetworkFirst",
            options: {
              cacheName: "umacompatcalc-data",
              networkTimeoutSeconds: 5,
              expiration: {
                maxEntries: 10,
                maxAgeSeconds: 60 * 60 * 24 * 30,
              },
            },
          },
        ],
      },
    }),
  ],
  worker: {
    format: "es",
  },
});
