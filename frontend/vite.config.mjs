import { defineConfig } from "vite"
import tailwindcss from "@tailwindcss/vite"
import { fileURLToPath } from "node:url"

// Bundle the React landing page for FastAPI, without a second web server.
export default defineConfig({
  base: "/studysync/",
  publicDir: "public",
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
    dedupe: ["react", "react-dom", "framer-motion", "lucide-react"],
  },
  define: { "process.env.NEXT_PUBLIC_ASSET_PREFIX": JSON.stringify("/studysync") },
  plugins: [
    {
      name: "strip-client-directive",
      enforce: "pre",
      transform(code) {
        if (/^["']use client["']/.test(code)) return code.replace(/^["']use client["'];?/, "")
      },
    },
    tailwindcss(),
  ],
  css: { postcss: { plugins: [] } },
})
