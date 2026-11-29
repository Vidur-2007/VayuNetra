// Run the root venv's Python in a service folder: node scripts/py.mjs <folder> <args...>  (Windows and macOS/Linux)
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const py = process.platform === 'win32' ? join(root, '.venv', 'Scripts', 'python.exe') : join(root, '.venv', 'bin', 'python');
if (!existsSync(py)) {
  console.error(`No Python venv at ${py}. Run: npm run setup:api`);
  process.exit(1);
}
const [folder, ...args] = process.argv.slice(2);
const r = spawnSync(py, args, { cwd: join(root, folder), stdio: 'inherit' });
process.exit(r.status ?? 1);
