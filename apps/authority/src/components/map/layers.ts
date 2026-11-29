// City Map layers (C1). Order = draw order bottom → top and the order in the layer panel.
import type { Fire, Hotspot, Incident, Station } from '@/contract/types';
import type { FeatureKind, WardNaqi } from '@/lib/api/endpoints';

export type LayerId =
  | 'wards'
  | 'heat'
  | 'hotspots'
  | 'industrial'
  | 'construction'
  | 'school'
  | 'hospital'
  | 'fires'
  | 'stations'
  | 'incidents'
  | 'wind'
  | 'scenario'
  | 'population'
  | 'buffers';

export interface LayerDef {
  id: LayerId;
  /** Map symbol shown in the panel, so the panel doubles as the symbol legend. */
  glyph: string;
  label: string;
  hint: string;
  /** On when the map first opens. */
  initial: boolean;
}

export const LAYERS: LayerDef[] = [
  { id: 'wards', glyph: '▦', label: 'Ward NAQI', hint: 'Interpolated ward index', initial: true },
  { id: 'heat', glyph: '▒', label: 'PM2.5 heatmap', hint: 'Interpolated grid', initial: false },
  { id: 'hotspots', glyph: '⬡', label: 'Hotspots', hint: 'Exposure priority', initial: true },
  { id: 'industrial', glyph: '▧', label: 'Industry', hint: 'OpenStreetMap', initial: false },
  { id: 'construction', glyph: '⬚', label: 'Construction', hint: 'OpenStreetMap', initial: false },
  { id: 'school', glyph: 'S', label: 'Schools', hint: 'OpenStreetMap', initial: false },
  { id: 'hospital', glyph: 'H', label: 'Hospitals', hint: 'OpenStreetMap', initial: false },
  { id: 'fires', glyph: '▲', label: 'Fires', hint: 'NASA FIRMS, last 24 h', initial: true },
  { id: 'stations', glyph: '●', label: 'Stations', hint: 'Dashed ring = simulated', initial: true },
  { id: 'incidents', glyph: '!', label: 'Incidents', hint: 'Open incidents', initial: true },
  { id: 'wind', glyph: '≋', label: 'Wind', hint: 'Moving particles', initial: true },
  { id: 'scenario', glyph: '◭', label: 'Plume and scenario', hint: 'Downwind cone, with or without actions', initial: false },
  { id: 'population', glyph: '▤', label: 'Population', hint: 'People per ward (exposure)', initial: false },
  { id: 'buffers', glyph: '◎', label: 'School and hospital buffers', hint: '500 m around each site', initial: false },
];

export const FEATURE_LAYERS: FeatureKind[] = ['industrial', 'construction', 'school', 'hospital'];

/** What the right drawer shows. */
export type Selection =
  | { kind: 'ward'; id: string }
  | { kind: 'station'; station: Station }
  | { kind: 'hotspot'; hotspot: Hotspot }
  | { kind: 'fire'; fire: Fire }
  | { kind: 'incident'; incident: Incident }
  | { kind: 'feature'; feature: GeoJSON.Feature<GeoJSON.Geometry, { id: string; kind: FeatureKind; name?: string; source: string }> };

export interface LayerStatus {
  loading?: boolean;
  error?: unknown;
  retry?: () => void;
  count?: number;
  /** Shown instead of the count, e.g. "Paused: reduced motion". */
  note?: string;
}

export type WardNaqiMap = Map<string, WardNaqi['naqi']>;
