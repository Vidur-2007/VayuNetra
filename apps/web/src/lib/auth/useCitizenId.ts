// Demo auth (D0.3): the citizen app has no login screen (master §12.8 route list has none). Each device gets
// a stable anonymous citizen id, used to scope push subscriptions and "my reports" in hybrid/live mode.
const KEY = 'vn.citizenId';

function makeId(): string {
  return `citizen-${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36)}`;
}

export function getCitizenId(): string {
  try {
    const existing = localStorage.getItem(KEY);
    if (existing) return existing;
    const id = makeId();
    localStorage.setItem(KEY, id);
    return id;
  } catch {
    return makeId();
  }
}
