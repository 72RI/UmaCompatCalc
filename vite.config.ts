import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  base: process.env.VITE_BASE_PATH ?? "./",
  plugins: [
    tailwindcss(),
    svelte(),
    VitePWA({
      registerType: "prompt",
      includeAssets: ["icons/icon.svg", "icons/icon-maskable.svg", "data/source.kt", "data/version.json"],
      manifest: {
        name: "UmaSearch - ウマ娘 継承相性探索",
        short_name: "UmaSearch",
        description: "ウマ娘 継承ツリーの厳密最良優先・高速相性探索 PWA",
        theme_color: "#00838f",
        background_color: "#0f172a",
        display: "standalone",
        scope: "./",
        start_url: "./",
        lang: "ja",
        icons: [
          {
            src: "icons/icon.svg",
            sizes: "any",
            type: "image/svg+xml",
            purpose: "any",
          },
          {
            src: "icons/icon-maskable.svg",
            sizes: "any",
            type: "image/svg+xml",
            purpose: "maskable",
          },
        ],
      },
      workbox: {
        globPatterns: ["**/*.{js,css,html,svg,json,kt,woff2}"],
        runtimeCaching: [
          {
            urlPattern: /\/data\/(version\.json|source\.kt)$/,
            handler: "StaleWhileRevalidate",
            options: {
              cacheName: "umasearch-data",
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
