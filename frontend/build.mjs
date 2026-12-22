import { build as bundle } from "esbuild"
import { build } from "vite"
import { createElement } from "react"
import { renderToString } from "react-dom/server"
import { readFile, writeFile } from "node:fs/promises"
import config from "./vite.config.mjs"

// Pre-render the same page we hydrate in the browser. The workspace link is
// usable as soon as the HTML arrives, even before the animation code loads.
await bundle({
  entryPoints: ["src/App.tsx"],
  bundle: true,
  platform: "node",
  format: "esm",
  packages: "external",
  alias: config.resolve.alias,
  define: config.define,
  outfile: "node_modules/.landing.mjs",
})
const { default: Page } = await import("./node_modules/.landing.mjs")
const markup = renderToString(createElement(Page))
await build()
const html = await readFile("dist/index.html", "utf8")
await writeFile("dist/index.html", html.replace("<!--landing-->", () => markup))
