// Publish the built Svelte islands + Tailwind stylesheet at the stable paths
// base.html and app/main.py expect, plus pre-compressed .br/.gz siblings so
// CachedStaticFiles can serve compressed bytes without per-request CPU.
import {
  copyFileSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import { resolve } from 'node:path';
import { brotliCompressSync, constants as zlibConstants, gzipSync } from 'node:zlib';

const root = resolve(import.meta.dirname, '..');
const dist = resolve(root, 'dist');
const built = resolve(dist, 'assets');
const staticDir = resolve(root, '../app/static');
const staticAssetsDir = resolve(staticDir, 'assets');
mkdirSync(staticAssetsDir, { recursive: true });

const compressible = /\.(css|js)$/;
let copied = 0;

// Remove stale hashed chunks from previous builds; keep fonts, licenses, images.
for (const name of readdirSync(staticAssetsDir)) {
  if (/\.(js|css)(\.(br|gz))?$/.test(name)) {
    rmSync(resolve(staticAssetsDir, name), { force: true });
  }
}

function publish(source, target) {
  copyFileSync(source, target);
  const bytes = readFileSync(source);
  writeFileSync(`${target}.gz`, gzipSync(bytes, { level: 9 }));
  writeFileSync(
    `${target}.br`,
    brotliCompressSync(bytes, {
      params: { [zlibConstants.BROTLI_PARAM_QUALITY]: 11 },
    }),
  );
  copied += 1;
}

// Entry lives at /static/app.js; its hashed island chunks sit under
// /static/assets/ so relative dynamic imports resolve from the entry's URL.
publish(resolve(dist, 'app.js'), resolve(staticDir, 'app.js'));
for (const name of readdirSync(built)) {
  if (!compressible.test(name)) continue;
  const target = name === 'app.css'
    ? resolve(staticDir, 'app.css')
    : resolve(staticAssetsDir, name);
  publish(resolve(built, name), target);
}
console.log(`Copied ${copied} asset(s) with .br/.gz variants to app/static`);
