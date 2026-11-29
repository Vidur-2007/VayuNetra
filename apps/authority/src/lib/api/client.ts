// API client — master §8.3. Two services (A data on VITE_DATA_API, B intel on VITE_INTEL_API) and three modes:
//   mock   → own mocks only
//   hybrid → real API, falling back to mocks on network error / timeout / 404 / 501 (counted for the badge)
//   live   → real API, no fallback
import { create } from 'zustand';
import type { ApiError } from '@/contract/types';

export type ApiMode = 'mock' | 'hybrid' | 'live';
export type Service = 'data' | 'intel';

const env = import.meta.env;
const MODES: readonly string[] = ['mock', 'hybrid', 'live'];
export const API_MODE: ApiMode = (MODES.includes(env.VITE_API_MODE ?? '') ? env.VITE_API_MODE : 'mock') as ApiMode;

const strip = (s: string) => s.replace(/\/$/, '');
export const BASES: Record<Service, string> = {
  data: strip(env.VITE_DATA_API || 'http://localhost:8000/api'),
  intel: strip(env.VITE_INTEL_API || 'http://localhost:8001/api'),
};

/** Normalised error thrown by every call. */
export class ApiRequestError extends Error {
  status: number;
  code: string;
  detail?: unknown;
  constructor(status: number, code: string, message: string, detail?: unknown) {
    super(message);
    this.name = 'ApiRequestError';
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

// ---------------------------------------------------------------- hybrid fallback tracking (MockBadge)

interface FallbackState {
  count: number;
  paths: Record<string, number>;
  record: (path: string) => void;
}
export const useMockFallbacks = create<FallbackState>((set) => ({
  count: 0,
  paths: {},
  record: (path) => set((s) => ({ count: s.count + 1, paths: { ...s.paths, [path]: (s.paths[path] ?? 0) + 1 } })),
}));

// ---------------------------------------------------------------- query strings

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

// ---------------------------------------------------------------- mock

const loadMocks = () => import('@/mocks');
const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms);
    signal?.addEventListener('abort', () => {
      clearTimeout(t);
      reject(new DOMException('Aborted', 'AbortError'));
    });
  });

async function viaMock<T>(service: Service, method: string, path: string, query: Query | undefined, body: unknown, signal?: AbortSignal): Promise<T> {
  const m = await loadMocks();
  await sleep(180 + Math.floor(Math.random() * 320) + (m.mockFlags?.slowMs() ?? 0), signal);
  try {
    return (await m.runMock(service, method, path, query ?? {}, body)) as T;
  } catch (e) {
    if (e instanceof m.MockHttpError) throw new ApiRequestError(e.status, e.code, e.message, e.detail);
    throw e;
  }
}

// ---------------------------------------------------------------- live

const timeoutFor = (method: string) => (method === 'POST' ? 25_000 : 12_000);

async function viaLive<T>(service: Service, method: string, path: string, query: Query | undefined, body: unknown, signal?: AbortSignal, headers?: Record<string, string>): Promise<T> {
  const h: Record<string, string> = { Accept: 'application/json', ...headers };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined && body !== null) {
    h['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  const ctrl = new AbortController();
  const limit = timeoutFor(method);
  const timer = setTimeout(() => ctrl.abort(), limit);
  const onAbort = () => ctrl.abort();
  signal?.addEventListener('abort', onAbort);
  let res: Response;
  try {
    res = await fetch(`${BASES[service]}${path}${buildQuery(query)}`, { method, headers: h, body: payload, signal: ctrl.signal });
  } catch (e) {
    if (ctrl.signal.aborted && !signal?.aborted) throw new ApiRequestError(0, 'timeout', `Timed out after ${limit / 1000} s`);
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
      /* non-JSON body */
    }
    throw new ApiRequestError(res.status, err?.error?.code ?? `http_${res.status}`, err?.error?.message ?? res.statusText, err?.error?.detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/**
 * Hybrid fallback rules. Unreachable server or timeout → mocks for either service. A 404/501 falls back only
 * for A (data), whose endpoints are still landing. B (intel) implements every route C uses, so its 4xx are real
 * answers (e.g. 404 no_verification) and must reach the screen.
 */
const shouldFallback = (e: unknown, service: Service) =>
  e instanceof TypeError ||
  (e instanceof ApiRequestError && (e.code === 'timeout' || e.status === 0 || (service === 'data' && (e.status === 404 || e.status === 501))));

// ---------------------------------------------------------------- public

export interface RequestOptions {
  query?: Query;
  body?: unknown;
  signal?: AbortSignal;
  headers?: Record<string, string>;
  mode?: ApiMode;
  /** Hybrid only: false = never fall back to mocks for this call (the real endpoint exists). */
  fallback?: boolean;
}

export async function request<T>(service: Service, method: 'GET' | 'POST', path: string, opts: RequestOptions = {}): Promise<T> {
  const mode = opts.mode ?? API_MODE;
  if (mode === 'mock') return viaMock<T>(service, method, path, opts.query, opts.body, opts.signal);
  if (mode === 'live') return viaLive<T>(service, method, path, opts.query, opts.body, opts.signal, opts.headers);
  try {
    return await viaLive<T>(service, method, path, opts.query, opts.body, opts.signal, opts.headers);
  } catch (e) {
    if ((e as Error)?.name === 'AbortError' || opts.fallback === false || !shouldFallback(e, service)) throw e;
    console.info('[mock-fallback]', service, path);
    useMockFallbacks.getState().record(`${service}:${path}`);
    return viaMock<T>(service, method, path, opts.query, opts.body, opts.signal);
  }
}

/** Absolute URL for an SSE endpoint on a service. */
export const streamUrl = (service: Service, path: string, query?: Query) => `${BASES[service]}${path}${buildQuery(query)}`;

export function errorMessage(e: unknown): string {
  if (e instanceof ApiRequestError) {
    if (e.status === 0 || e.code === 'timeout') return 'The server did not answer in time. Check the connection and retry.';
    if (e.status === 404) return 'Not found.';
    if (e.status === 409) return e.message || 'That action is not possible in the current state.';
    if (e.status === 403) return 'This action needs the authority role.';
    if (e.status >= 500) return 'The server had a problem. Retry in a moment.';
    return e.message;
  }
  if (e instanceof TypeError) return 'Network error. Check the connection and retry.';
  return e instanceof Error ? e.message : String(e);
}
