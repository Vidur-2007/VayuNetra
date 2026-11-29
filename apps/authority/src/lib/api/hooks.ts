// Query hooks over `api` (TanStack Query). Pages use these; mutations live next to the screens that own them.
import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { IncidentStatus, Pollutant } from '@/contract/types';
import { api, qk, type FeatureKind } from './endpoints';

const MIN = 60_000;

export const useHealth = () => useQuery({ queryKey: qk.health, queryFn: ({ signal }) => api.health(signal), staleTime: MIN });
export const useWards = () => useQuery({ queryKey: qk.wards, queryFn: ({ signal }) => api.wards(signal), staleTime: Infinity });
export const useFeatures = (kind: FeatureKind, enabled = true) =>
  useQuery({ queryKey: qk.features(kind), queryFn: ({ signal }) => api.features(kind, signal), staleTime: Infinity, enabled });
export const useStations = () => useQuery({ queryKey: qk.stations, queryFn: ({ signal }) => api.stations(signal), staleTime: 5 * MIN });
export const useAirWards = () => useQuery({ queryKey: qk.airWards, queryFn: ({ signal }) => api.airWards(signal), staleTime: 5 * MIN });
export const useGrid = (p: Pollutant, enabled = true) =>
  useQuery({ queryKey: qk.grid(p), queryFn: ({ signal }) => api.grid(p, signal), staleTime: 5 * MIN, enabled });
export const useWindField = (enabled = true) =>
  useQuery({ queryKey: qk.windField, queryFn: ({ signal }) => api.windField(signal), staleTime: 10 * MIN, enabled });
export const useFires = (sinceH = 24) => useQuery({ queryKey: qk.fires(sinceH), queryFn: ({ signal }) => api.fires(sinceH, signal), staleTime: 5 * MIN });
export const useHotspots = () => useQuery({ queryKey: qk.hotspots, queryFn: ({ signal }) => api.hotspots(signal), staleTime: 5 * MIN });
export const useEpisodes = () => useQuery({ queryKey: qk.episodes, queryFn: ({ signal }) => api.episodes(signal), staleTime: 5 * MIN });
export const useForecast = (q: { kind: 'station' | 'ward'; id: string; pollutant: Pollutant | 'naqi'; explain?: boolean } | null) =>
  useQuery({ queryKey: qk.forecast(q ?? {}), queryFn: ({ signal }) => api.forecast(q!, signal), enabled: !!q, staleTime: 5 * MIN });
export const useTrustMetrics = () => useQuery({ queryKey: qk.trustMetrics, queryFn: ({ signal }) => api.trustMetrics(signal), staleTime: 10 * MIN });
export const useTrustSources = () => useQuery({ queryKey: qk.trustSources, queryFn: ({ signal }) => api.trustSources(signal), staleTime: MIN });
export const useReplayState = () => useQuery({ queryKey: qk.replay, queryFn: ({ signal }) => api.replayState(signal), staleTime: 30_000 });

export const useIncidents = (status?: IncidentStatus) =>
  useQuery({ queryKey: qk.incidents(status), queryFn: ({ signal }) => api.incidents(status, signal), staleTime: 30_000 });
export const useIncident = (id: string | undefined) =>
  useQuery({ queryKey: qk.incident(id ?? ''), queryFn: ({ signal }) => api.incident(id!, signal), enabled: !!id });
export const useInvestigation = (id: string | undefined) =>
  useQuery({ queryKey: qk.investigation(id ?? ''), queryFn: ({ signal }) => api.investigation(id!, signal), enabled: !!id });
export const useActions = () => useQuery({ queryKey: qk.actions, queryFn: ({ signal }) => api.actions(signal), staleTime: 10 * MIN });
export const useVerification = (incidentId: string | undefined) =>
  useQuery({ queryKey: qk.verification(incidentId ?? ''), queryFn: ({ signal }) => api.verification(incidentId!, signal), enabled: !!incidentId, retry: false });
export const useAlerts = (q: { ward_id?: string; audience?: 'citizen' | 'authority' } = {}) =>
  useQuery({ queryKey: qk.alerts(q), queryFn: ({ signal }) => api.alerts(q, signal), staleTime: 30_000 });
export const useBrief = () => useQuery({ queryKey: qk.brief, queryFn: ({ signal }) => api.briefToday(signal), staleTime: 5 * MIN });
export const useIntelMetrics = () => useQuery({ queryKey: qk.intelMetrics, queryFn: ({ signal }) => api.intelMetrics(signal), staleTime: 10 * MIN });

/** Ward id → display name (falls back to the id while wards load or for unknown ids). */
export function useWardName() {
  const { data } = useWards();
  const names = useMemo(() => new Map(data?.features.map((f) => [f.properties.id, f.properties.name])), [data]);
  return (id: string) => names.get(id) ?? id;
}
