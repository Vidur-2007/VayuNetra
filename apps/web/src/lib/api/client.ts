// fetch wrapper: mock | hybrid | live modes (master §4.2, §8.3). D talks to two backends until integration —
// A's Data API (VITE_DATA_API) and B's Intelligence API (VITE_INTEL_API) — chosen per call via `service`.
import type { ApiError } from '@/contract/types';

export type ApiMode = 'mock' | 'hybrid' | 'live';
export type Service = 'data' | 'intel';

const env = import.meta.env;
const MODES: readonly string[] = ['mock', 'hybrid', 'live'];
export const API_MODE: ApiMode = (
  env.VITE_API_MODE && MODES.includes(env.VITE_API_MODE) ? env.VITE_API_MODE : 'mock'
) as ApiMode;

function resolveBase(raw: string): string {
  const trimmed = raw.replace(/\/$/, '');
  if (trimmed.startsWith('/') && typeof window !== 'undefined') return `${window.location.origin}${trimmed}`;
  return trimmed;
}

export const DATA_BASE = resolveBase(env.VITE_DATA_API || 'http://localhost:8000/api');
export const INTEL_BASE = resolveBase(env.VITE_INTEL_API || 'http://localhost:8001/api');
const baseFor = (service: Service) => (service === 'data' ? DATA_BASE : INTEL_BASE);

export class ApiRequestError extends Error {
  status: number;
  code: string;
  details?: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = 'ApiRequestError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

// ---------------------------------------------------------------- mock fallback counter (hybrid badge, D0.3)

type FallbackListener = () => void;
const fallbackListeners = new Set<FallbackListener>();
let fallbackCount = 0;
export function recordFallback(path: string) {
  fallbackCount += 1;
  console.info('[mock-fallback]', path);
  fallbackListeners.forEach((l) => l());
}
export function useMockFallbackCountSnapshot() {
  return fallbackCount;
}
export function onFallback(cb: FallbackListener) {
  fallbackListeners.add(cb);
  return () => fallbackListeners.delete(cb);
}

// ---------------------------------------------------------------- mock execution

let mockModule: Promise<typeof import('@/mocks/index')> | null = null;
const loadMocks = () => (mockModule ??= import('@/mocks/index'));

const latency = () => 150 + Math.floor(Math.random() * 350);
const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms);
    signal?.addEventListener('abort', () => {
      clearTimeout(t);
      reject(new DOMException('Aborted', 'AbortError'));
    });
  });

async function viaMock<T>(
  service: Service,
  method: string,
  pathWithQuery: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const m = await loadMocks();
  await sleep(latency(), signal);
  try {
    return (await m.runMock(service, method, pathWithQuery, body)) as T;
  } catch (e) {
    if (e instanceof m.MockHttpError) throw new ApiRequestError(e.status, e.code, e.message);
    throw e;
  }
}

// ---------------------------------------------------------------- live execution

async function viaLive<T>(
  service: Service,
  method: string,
  pathWithQuery: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined && body !== null) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  const ctrl = new AbortController();
  const limit = method === 'POST' ? 25_000 : 12_000;
  const timer = setTimeout(() => ctrl.abort(), limit);
  const onAbort = () => ctrl.abort();
  signal?.addEventListener('abort', onAbort);
  let res: Response;
  try {
    res = await fetch(`${baseFor(service)}${pathWithQuery}`, { method, headers, body: payload, signal: ctrl.signal });
  } catch (e) {
    if (ctrl.signal.aborted && !signal?.aborted) throw new ApiRequestError(0, 'timeout', `Timed out after ${limit} ms`);
    throw e;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', onAbort);
  }
  if (!res.ok) {
    let err: ApiError | undefined;
    try {
      err = (await res.json()) as ApiError;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiRequestError(res.status, err?.error?.code ?? `http_${res.status}`, err?.error?.message ?? res.statusText, err?.error?.detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const shouldFallback = (e: unknown) =>
  e instanceof TypeError ||
  (e instanceof ApiRequestError && (e.code === 'timeout' || e.status === 404 || e.status === 501));

// ---------------------------------------------------------------- public API

export type Query = Record<string, string | number | boolean | null | undefined | string[]>;

export function buildQuery(q?: Query): string {
  if (!q) return '';
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) {
    if (v === undefined || v === null || v === '') continue;
    p.set(k, Array.isArray(v) ? v.join(',') : String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : '';
}

export interface RequestOptions {
  query?: Query;
  body?: unknown;
  signal?: AbortSignal;
  mode?: ApiMode;
}

export async function request<T>(service: Service, method: 'GET' | 'POST', path: string, opts: RequestOptions = {}): Promise<T> {
  const full = `${path}${buildQuery(opts.query)}`;
  const mode = opts.mode ?? API_MODE;
  if (mode === 'mock') return viaMock<T>(service, method, full, opts.body, opts.signal);
  if (mode === 'live') return viaLive<T>(service, method, full, opts.body, opts.signal);
  try {
    return await viaLive<T>(service, method, full, opts.body, opts.signal);
  } catch (e) {
    if ((e as Error)?.name === 'AbortError') throw e;
    if (!shouldFallback(e)) throw e;
    recordFallback(path);
    return viaMock<T>(service, method, full, opts.body, opts.signal);
  }
}

export const get = <T>(service: Service, path: string, query?: Query, signal?: AbortSignal) =>
  request<T>(service, 'GET', path, { query, signal });
export const post = <T>(service: Service, path: string, body?: unknown, query?: Query) =>
  request<T>(service, 'POST', path, { body: body ?? {}, query });

export function errorMessage(e: unknown): string {
  if (e instanceof ApiRequestError) {
    if (e.code === 'timeout' || e.status === 0) return 'Network error. Check your connection and try again.';
    if (e.status === 404) return 'Not found.';
    if (e.status >= 500) return 'The server had a problem. Try again.';
  }
  if (e instanceof Error) return e.message;
  return String(e);
}
