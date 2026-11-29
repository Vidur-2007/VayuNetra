// Integration I1: create the root Python venv (3.11) and install both services (root requirements-dev.txt).
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..');
const win = process.platform === 'win32';
const venvPy = win ? join(root, '.venv', 'Scripts', 'python.exe') : join(root, '.venv', 'bin', 'python');
if (!existsSync(venvPy)) {
  const [cmd, args] = win ? ['py', ['-3.11', '-m', 'venv', '.venv']] : ['python3.11', ['-m', 'venv', '.venv']];
  execFileSync(cmd, args, { cwd: root, stdio: 'inherit' });
}
execFileSync(venvPy, ['-m', 'pip', 'install', '-r', 'requirements-dev.txt'], { cwd: root, stdio: 'inherit' });
