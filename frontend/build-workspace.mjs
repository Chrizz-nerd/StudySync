// Compile the FastAPI workspace separately so it can render without the Tailwind CDN.
import { readFile, writeFile } from "node:fs/promises"
import { fileURLToPath } from "node:url"
import { compile } from "@tailwindcss/node"
import { Scanner } from "@tailwindcss/oxide"
import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import * as icons from "lucide-react"

const base = fileURLToPath(new URL(".", import.meta.url))
const assets = new URL("../backend/static/", import.meta.url)
const template = await readFile(new URL("workspace-theme.css", import.meta.url), "utf8")
const compiler = await compile(template, { base, onDependency() {} })
const files = await Promise.all(["workspace.html", "app.js"].map(async file => ({
  content: await readFile(new URL(file, assets), "utf8"), extension: file.split(".").pop()
})))
const classes = new Scanner({ sources: [] }).scanFiles(files)
if (!classes.includes("flex")) throw new Error("Workspace class scan failed")
await writeFile(new URL("workspace-utilities.css", assets), compiler.build(classes))

const names = {
  settings: "Settings", psychology: "BrainCircuit", edit_note: "PanelsTopLeft",
  sun: "Sun", moon: "Moon", volume: "Volume2", muted: "VolumeX",
  forum: "MessagesSquare", description: "FileText", folder_open: "FolderOpen", download: "Download",
  quiz: "ClipboardCheck", add: "Plus", help: "CircleHelp", cloud_upload: "CloudUpload",
  auto_awesome: "Sparkles", chevron_left: "ChevronLeft", chevron_right: "ChevronRight",
  skip_previous: "SkipBack", skip_next: "SkipForward", play_arrow: "Play", pause: "Pause",
  close: "X", content_copy: "Copy", send: "Send", restart_alt: "RotateCcw",
  info: "Info", schedule: "Clock", arrow_forward: "ArrowRight"
}
const license = await readFile(new URL("node_modules/lucide-react/LICENSE", import.meta.url), "utf8")
const symbols = Object.entries(names).map(([id,name]) => {
  const svg = renderToStaticMarkup(createElement(icons[name]))
  const paths = svg.slice(svg.indexOf(">") + 1, -6)
  return `<symbol id="${id}" viewBox="0 0 24 24">${paths}</symbol>`
})
await writeFile(new URL("workspace-icons.svg", assets),
  `<svg xmlns="http://www.w3.org/2000/svg">\n<!-- ${license.replaceAll("--", "—")} -->\n${symbols.join("\n")}\n</svg>\n`)
