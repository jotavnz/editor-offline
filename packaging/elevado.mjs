// I-3 (security sign-off 2.7): build-side helpers for the verification of what the installer runs elevated.
//   writeElevatedManifest(resDir)  -> <resDir>/installer/elevado.sha256: "<sha256>  <installer|python>\<rel>" for every file under
//                                     resources/installer and resources/python (sorted). Its SHA-256 is compiled into the NSIS script.
//   nsisWriteFileMacro(name, target, text) -> an NSIS macro that writes `text` to `target` from strings inside the installer, so the
//                                     verifier itself never travels through the user's %TEMP%.
import { createHash } from 'node:crypto'
import { lstatSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'

const sha256 = (f) => createHash('sha256').update(readFileSync(f)).digest('hex')
const SKIP = new Set(['installer\\elevado.sha256', 'installer\\verificar-elevado.ps1'])

function walk(dir, rel, out) {
  for (const name of readdirSync(dir).sort()) {
    const full = path.join(dir, name)
    const r = `${rel}\\${name}`
    const st = lstatSync(full)
    if (st.isSymbolicLink()) throw new Error(`link in the elevated tree: ${full}`)
    if (st.isDirectory()) walk(full, r, out)
    else if (!SKIP.has(r)) out.push(r)
  }
}

export function writeElevatedManifest(resDir) {
  const files = []
  for (const top of ['installer', 'python']) walk(path.join(resDir, top), top, files)
  files.sort()
  const lines = files.map((r) => {
    if (/[^\x20-\x7e]/.test(r)) throw new Error(`non-ASCII name in the elevated tree: ${r}`)
    return `${sha256(path.join(resDir, ...r.split('\\')))}  ${r}`
  })
  const out = path.join(resDir, 'installer', 'elevado.sha256')
  writeFileSync(out, lines.join('\r\n') + '\r\n', 'ascii')
  return out
}

/** One NSIS string literal: $ -> $$, " -> $\", tab -> $\t, end of line -> $\r$\n. */
function nsisString(line) {
  return line.replaceAll('$', '$$$$').replaceAll('"', '$\\"').replaceAll('\t', '$\\t')
}

export function nsisWriteFileMacro(name, target, text) {
  const lines = text.replace(/\r\n/g, '\n').split('\n')
  if (lines[lines.length - 1] === '') lines.pop()
  const body = lines.map((l) => {
    if (/[^\x09\x20-\x7e]/.test(l)) throw new Error(`non-ASCII text cannot be written by NSIS: ${l}`)
    const s = `  FileWrite $R8 "${nsisString(l)}$\\r$\\n"`
    if (s.length > 1000) throw new Error('line too long for NSIS')
    return s
  })
  return [
    `!macro ${name}`,
    '  ClearErrors',
    `  FileOpen $R8 "${target}" w`,
    ...body,
    '  FileClose $R8',
    '!macroend',
    ''
  ].join('\n')
}
