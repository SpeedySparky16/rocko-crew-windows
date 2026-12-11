// usage: node scripts/bridge-stills.mjs <outPrefix> <frame,frame,...> [scale]  (bundles once, GPU via ANGLE, jpeg)
// BRIDGE_ENTRY=src/sandboxes/<name>/index.tsx renders a sandbox copy instead of the main project entry.
// Browser: BRIDGE_BROWSER=<path> if set; otherwise the headless shell Remotion already downloaded into the
// node_modules/.remotion folder this script resolves @remotion/renderer from (EditCrew: tools/remotion), or Chrome on
// Windows. It never lets Remotion download a browser: with none found it stops and says so.
// On the Mac (EditCrew), keep the display awake and bundles off the system temp, as tools/remotion/render.sh does:
//   REMOTION_TMP={{ROCKO}}/tools/remotion/.tmp caffeinate -dimsu node scripts/bridge-stills.mjs ...
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
// Remotion bundles fill the temp folder (~1.3 GB each): set REMOTION_TMP to a folder on a big drive
if (process.env.REMOTION_TMP) {
  fs.mkdirSync(process.env.REMOTION_TMP, { recursive: true });
  process.env.TEMP = process.env.TMP = process.env.TMPDIR = process.env.REMOTION_TMP;
}
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";

function findBrowser() {
  if (process.env.BRIDGE_BROWSER) return process.env.BRIDGE_BROWSER;
  let dir = path.dirname(fileURLToPath(import.meta.resolve("@remotion/renderer")));
  while (path.basename(dir) !== "node_modules" && path.dirname(dir) !== dir) dir = path.dirname(dir);
  const shells = path.join(dir, ".remotion", "chrome-headless-shell");
  const exe = process.platform === "win32" ? "chrome-headless-shell.exe" : "chrome-headless-shell";
  for (const ver of fs.existsSync(shells) ? fs.readdirSync(shells).sort().reverse() : []) {
    for (const plat of fs.readdirSync(path.join(shells, ver)).filter((p) => !p.startsWith("."))) {
      const p = path.join(shells, ver, plat, `chrome-headless-shell-${plat}`, exe);
      if (fs.existsSync(p)) return p;
    }
  }
  const win = "C:/Program Files/Google/Chrome/Application/chrome.exe";
  if (process.platform === "win32" && fs.existsSync(win)) return win;
  console.error(`No browser found (looked in ${shells}). Set BRIDGE_BROWSER to a Chrome or chrome-headless-shell; this script does not download one.`);
  process.exit(1);
}

const [prefix, frames, scale = "0.5"] = process.argv.slice(2);
const browserExecutable = findBrowser();
const chromiumOptions = { gl: "angle" };
const serveUrl = await bundle({ entryPoint: path.resolve(process.env.BRIDGE_ENTRY || "src/index.ts"), publicDir: path.resolve("public") });
const composition = await selectComposition({ serveUrl, id: "BridgeShort", browserExecutable, chromiumOptions });
const onBrowserLog = (l) => { if (l.type === "error" || l.type === "warning") console.log(`[${l.type}]`, l.text.slice(0, 300)); };
for (const f of frames.split(",").map(Number)) {
  const t0 = Date.now();
  await renderStill({ composition, serveUrl, frame: f, output: `${prefix}${f}.jpg`, imageFormat: "jpeg", jpegQuality: 88, scale: Number(scale),
    browserExecutable, chromiumOptions, timeoutInMilliseconds: 180000, onBrowserLog });
  console.log("still", f, ((Date.now() - t0) / 1000).toFixed(1) + "s");
}
