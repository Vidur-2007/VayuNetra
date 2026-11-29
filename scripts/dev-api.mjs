// Integration I1: start the combined backend (Part A + Part B in-process, master §15.3) from the root venv.
// Works on Windows (.venv/Scripts) and macOS/Linux (.venv/bin). Run `npm run setup:api` once first.
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const py = process.platform === 'win32' ? join(root, '.venv', 'Scripts', 'python.exe') : join(root, '.venv', 'bin', 'python');
if (!existsSync(py)) {
  console.error(`No Python venv at ${py}. Run: npm run setup:api`);
  process.exit(1);
}
const host = process.env.API_HOST || '127.0.0.1';
const child = spawn(py, ['-m', 'uvicorn', 'vayunetra_api.main:app', '--host', host, '--port', '8000'], {
  cwd: join(root, 'services', 'api'),
  stdio: 'inherit',
  env: { ...process.env, PORTS_MODE: 'inproc' },
});
child.on('exit', (code) => process.exit(code ?? 0));
for (const sig of ['SIGINT', 'SIGTERM']) process.on(sig, () => child.kill(sig));
