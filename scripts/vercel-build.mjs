// Vercel build (vercel.json buildCommand): build both frontends, then assemble one static output folder —
// the citizen app (apps/web) at /, the authority app (apps/authority, Vite base /authority/) at /authority/.
// The Python backend (api/index.py) is built by Vercel separately from requirements.txt.
import { execSync } from 'node:child_process';
import { cpSync, existsSync, rmSync } from 'node:fs';
import { join, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const out = join(root, '.vercel-dist');

execSync('npm run build', { cwd: root, stdio: 'inherit' });

const web = join(root, 'apps', 'web', 'dist');
const authority = join(root, 'apps', 'authority', 'dist');
for (const dir of [web, authority]) {
  if (!existsSync(join(dir, 'index.html'))) throw new Error(`build output missing: ${dir}/index.html`);
}
rmSync(out, { recursive: true, force: true });
cpSync(web, out, { recursive: true });
cpSync(authority, join(out, 'authority'), { recursive: true });
console.log(`assembled ${out}: / (citizen) and /authority/ (authority)`);
