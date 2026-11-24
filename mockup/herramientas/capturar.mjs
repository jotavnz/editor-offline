// Captures every screen (and the main states) of the mockup with Edge headless and reports console errors.
// Usage: node capturar.mjs
import { launch } from "./cdp.mjs";
import { pathToFileURL } from "node:url";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { mkdirSync } from "node:fs";

const here = dirname(fileURLToPath(import.meta.url));
const idx = pathToFileURL(resolve(here, "../index.html")).href;
const out = resolve(here, "../capturas");
mkdirSync(out, { recursive: true });
const jobs = [
  ["01-espacio", "?x=1#s1", 1440, 900],
  ["02-biblioteca", "?x=1#s2", 1440, 900],
  ["03-nuevo-video-clips", "?x=1#s3:clip", 1440, 900],
  ["03b-nuevo-video-nombre", "?x=1#s3:paso2", 1440, 900],
  ["03c-nuevo-video-estilo", "?x=1#s3:paso3", 1440, 900],
  ["04-procesando", "?x=1#s4", 1440, 900],
  ["05-editor", "?x=1#s5", 1440, 900],
  ["05-editor-1280", "?x=1#s5", 1280, 800],
  ["06-cortes", "?x=1#s6", 1440, 900],
  ["07-subtitulos", "?x=1#s7", 1440, 900],
  ["08-revision", "?x=1#s8", 1440, 900],
  ["09-exportar", "?x=1#s9", 1440, 900],
  ["10-estilos", "?x=1#s10", 1440, 900],
  ["11-ajustes", "?x=1#s11", 1440, 900],
  ["fcb-05-editor", "?ws=fcb#s5", 1440, 900],
  ["fcb-02-biblioteca", "?ws=fcb#s2", 1440, 900],
  ["estado-biblioteca-vacia", "?x=1#s2:empty", 1440, 900],
  ["estado-archivo-no-video", "?x=1#s3:badfile", 1440, 900],
  ["estado-modelo-falta-nuevo-video", "?x=1#s3:model", 1440, 900],
  ["estado-modelo-falta-ajustes", "?x=1#s11:model", 1440, 900],
  ["estado-procesando-fallo", "?x=1#s4:fail", 1440, 900],
  ["estado-gpu-a-cpu", "?x=1#s4:gpu", 1440, 900],
  ["estado-disco-lleno-exportar", "?x=1#s9:disk", 1440, 900],
  ["estado-revision-bloqueada", "?x=1#s8:block", 1440, 900],
  ["estado-espacio-no-encontrado", "?x=1#s1:ruta", 1440, 900],
];
const only = process.argv[2];
const b = await launch();
let cur = "";
for (const [name, q, w, h] of jobs) {
  if (only && !name.includes(only)) continue;
  if (cur !== w + "x" + h) { await b.viewport(w, h); cur = w + "x" + h; }
  await b.goto(idx + q.replace("?x=1", "?x=" + name).replace("?ws=fcb", "?ws=fcb&x=" + name));
  // a reload with only the hash different does not reload; force by navigating to blank in between
  await b.shot(resolve(out, name + ".png"));
  console.log("ok", name);
}
console.log("Errores de consola/excepciones:", b.errors.length);
b.errors.forEach(e => console.log("  " + e));
await b.close();
