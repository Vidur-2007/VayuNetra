// Dev/test switches for the mock backend, read from localStorage so Playwright can force every screen state:
//   vn.mock.fail   comma-separated path prefixes that fail with 500 (e.g. "/air/wards,/forecast")
//   vn.mock.empty  comma-separated path prefixes that return an empty list / collection
//   vn.mock.slow   extra latency in ms on every call (shows loading skeletons)
//   vn.mock.speed  playback speed of recorded agent streams (default 1; tests use 8)
const read = (k: string) => {
  try {
    return localStorage.getItem(k) ?? '';
  } catch {
    return '';
  }
};
const list = (k: string) => read(k).split(',').map((s) => s.trim()).filter(Boolean);

export const mockFlags = {
  failsFor: (path: string) => list('vn.mock.fail').some((p) => path.startsWith(p)),
  emptyFor: (path: string) => list('vn.mock.empty').some((p) => path.startsWith(p)),
  slowMs: () => Number(read('vn.mock.slow')) || 0,
  speed: () => Math.max(0.1, Number(read('vn.mock.speed')) || 1),
};

/** Empty value of the same shape (list → [], FeatureCollection → no features, forecast → no points). */
export function emptyLike(v: unknown): unknown {
  if (Array.isArray(v)) return [];
  if (v && typeof v === 'object') {
    const o = v as Record<string, unknown>;
    if (o.type === 'FeatureCollection') return { ...o, features: [] };
    if (Array.isArray(o.points)) return { ...o, points: [] };
  }
  return v;
}
