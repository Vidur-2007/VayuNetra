// D10: every key in en exists in hi and te (and vice versa). Run with `npm run test:i18n`.
import en from '../src/lib/i18n/locales/en/common.json';
import hi from '../src/lib/i18n/locales/hi/common.json';
import te from '../src/lib/i18n/locales/te/common.json';

type Dict = { [k: string]: string | Dict };

function flatten(obj: Dict, prefix = ''): string[] {
  return Object.entries(obj).flatMap(([k, v]) => {
    const path = prefix ? `${prefix}.${k}` : k;
    return typeof v === 'string' ? [path] : flatten(v, path);
  });
}

const enKeys = new Set(flatten(en as Dict));
const hiKeys = new Set(flatten(hi as Dict));
const teKeys = new Set(flatten(te as Dict));

function diff(a: Set<string>, b: Set<string>): string[] {
  return [...a].filter((k) => !b.has(k));
}

let ok = true;
for (const [name, keys] of [
  ['hi', hiKeys],
  ['te', teKeys],
] as const) {
  const missing = diff(enKeys, keys);
  const extra = diff(keys, enKeys);
  if (missing.length) {
    ok = false;
    console.error(`[i18n] ${name} is missing: ${missing.join(', ')}`);
  }
  if (extra.length) {
    ok = false;
    console.error(`[i18n] ${name} has extra keys not in en: ${extra.join(', ')}`);
  }
}

if (ok) {
  console.log(`[i18n] OK — ${enKeys.size} keys, en/hi/te complete.`);
} else {
  process.exit(1);
}
