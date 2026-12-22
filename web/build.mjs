// Bundles the page into dist/ with content-hashed names and writes index.html pointing at them.
import { build } from 'esbuild'
import fs from 'node:fs'
fs.rmSync('dist', { recursive: true, force: true })
// ja.css holds only the Japanese font: 120 slices that English visitors never need.
const out = await build({ entryPoints: ['src/main.js', 'src/style.css', 'src/ja.css'], bundle: true, minify: true, format: 'esm', target: ['es2022', 'safari16'], outdir: 'dist',
  entryNames: '[name]-[hash]', assetNames: 'a/[name]-[hash]', publicPath: '/static', loader: { '.webp': 'file', '.woff2': 'file', '.woff': 'empty' }, metafile: true, define: { 'process.env.NODE_ENV': '"production"' }, logLevel: 'warning' })
const made = Object.fromEntries(Object.entries(out.metafile.outputs).filter(([, o]) => o.entryPoint).map(([f, o]) => [o.entryPoint, f.replace('dist/', '')]))
for (const f of Object.values(made).filter(f => f.endsWith('.css'))) fs.writeFileSync('dist/' + f, fs.readFileSync('dist/' + f, 'utf8').replaceAll(',url() format("woff")', ''))   // every browser we support reads woff2
fs.cpSync('static', 'dist', { recursive: true })
fs.writeFileSync('dist/index.html', fs.readFileSync('src/index.html', 'utf8').replace('%JS%', made['src/main.js']).replace('%CSS%', made['src/style.css']).replace('%JA%', made['src/ja.css']))
console.log(Object.values(made).map(n => `${n} ${(fs.statSync('dist/' + n).size / 1024).toFixed(0)} KB`).join(', '))
