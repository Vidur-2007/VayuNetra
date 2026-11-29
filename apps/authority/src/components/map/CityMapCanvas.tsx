// City Map canvas (C1): Leaflet with every authority layer. Imperative Leaflet, one effect per layer.
// Lazy-loaded with the City Map page so Leaflet, heat, cluster and velocity stay out of the first chunk (§12.10).
// Moving layers (§12.7): only the wind particles; a new incident pulses exactly once (C2).
import { useEffect, useRef } from 'react';
import * as L from 'leaflet';
import { HeatLayer } from 'leaflet.heat';
import { MarkerClusterGroup } from 'leaflet.markercluster';
import 'leaflet/dist/leaflet.css';
import type { Fire, Hotspot, Incident, Station } from '@/contract/types';
import type { FeatureCollection, FeatureKind, GridCollection, WardCollection, WindField } from '@/lib/api/endpoints';
import { bandInfo, BANDS } from '@/lib/naqi';
import type { Pulse } from '@/lib/notifications';
import type { LayerId, Selection, WardNaqiMap } from './layers';
import { coneRing, type Plume } from '@/lib/geo';
import { themePalette, type MapPalette } from '@/lib/theme';

const TILE_URL = import.meta.env.VITE_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const HYDERABAD: L.LatLngTuple = [17.405, 78.47];

export interface CityMapData {
  wards?: WardCollection;
  wardNaqi?: WardNaqiMap;
  stations?: Station[];
  grid?: GridCollection;
  hotspots?: Hotspot[];
  fires?: Fire[];
  incidents?: Incident[];
  wind?: WindField;
  features: Partial<Record<FeatureKind, FeatureCollection>>;
  /** C10: plume cone for the active incident, and how much the chosen actions shrink it (0–1). */
  plume?: { cone: Plume; baselineFill: string; withFill: string; reduction: number; label: string; withLabel: string };
  scenarioMode?: 'baseline' | 'actions';
  /** C11: population per ward id. */
  population?: Map<string, number>;
  /** C11: earlier hotspot centroids per hotspot id (oldest first), drawn as a dotted trail. */
  hotspotTrail?: Map<string, [number, number][]>;
}

interface Props {
  data: CityMapData;
  visible: Record<LayerId, boolean>;
  focusWard?: string | null;
  selectedKey?: string | null;
  pulse?: Pulse | null;
  onPulseDone?: () => void;
  onSelect: (s: Selection) => void;
  reducedMotion: boolean;
}

// Map colours come from the theme tokens (read once; the theme does not change at runtime).
let palette: MapPalette | undefined;
const pal = () => (palette ??= themePalette());

const HEALTH_GLYPH: Record<Station['health'], string> = { ok: '', stale: '◷', flatline: '—', drift: '↗', offline: '○' };
const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!);

function stationIcon(s: Station) {
  const fill = s.naqi ? bandInfo(s.naqi.band).fill : pal().surface2;
  const glyph = HEALTH_GLYPH[s.health];
  return L.divIcon({
    className: 'vn-st',
    iconSize: [22, 22],
    iconAnchor: [11, 11],
    html: `<span class="vn-st-dot${s.is_simulated ? ' is-sim' : ''}${s.health !== 'ok' ? ' is-unhealthy' : ''}" style="--fill:${fill}"></span>${glyph ? `<span class="vn-st-health" aria-hidden="true">${glyph}</span>` : ''}`,
  });
}

const glyphIcon = (glyph: string, cls: string, size = 22) =>
  L.divIcon({ className: `vn-glyph ${cls}`, iconSize: [size, size], iconAnchor: [size / 2, size / 2], html: `<span aria-hidden="true">${glyph}</span>` });

export default function CityMapCanvas({ data, visible, focusWard, selectedKey, pulse, onPulseDone, onSelect, reducedMotion }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layers = useRef<Partial<Record<LayerId, L.Layer>>>({});
  const wardShapes = useRef<Map<string, L.Path>>(new Map());
  const selectRef = useRef(onSelect);
  selectRef.current = onSelect;

  // ---------------------------------------------------------------- map
  useEffect(() => {
    if (!el.current || mapRef.current) return;
    const m = L.map(el.current, { zoomControl: false, preferCanvas: false, minZoom: 9, maxZoom: 17 }).setView(HYDERABAD, 11);
    L.control.zoom({ position: 'topright' }).addTo(m); // Jakob's law: map controls top-right
    L.control.scale({ position: 'bottomright', imperial: false }).addTo(m);
    L.tileLayer(TILE_URL, { maxZoom: 18, className: 'vn-tiles', attribution: '© OpenStreetMap contributors' }).addTo(m);
    const panes: [string, number][] = [
      ['wards', 350],
      ['heat', 360],
      ['features', 380],
      ['hotspots', 390],
      ['wind', 420],
    ];
    for (const [name, z] of panes) m.createPane(name).style.zIndex = String(z);
    m.getPane('wind')!.style.pointerEvents = 'none';
    mapRef.current = m;
    return () => {
      m.remove();
      mapRef.current = null;
      layers.current = {};
    };
  }, []);

  /** Replace layer `id` with `make()` (or nothing) whenever deps change. */
  const set = (id: LayerId, make: (() => L.Layer | null) | null) => {
    const m = mapRef.current;
    if (!m) return;
    layers.current[id]?.remove();
    delete layers.current[id];
    const layer = make?.();
    if (layer) {
      layer.addTo(m);
      layers.current[id] = layer;
    }
  };

  // ---------------------------------------------------------------- wards (choropleth)
  useEffect(() => {
    wardShapes.current.clear();
    set(
      'wards',
      visible.wards && data.wards
        ? () =>
            L.geoJSON(data.wards!, {
              pane: 'wards',
              style: (f) => {
                const n = f ? data.wardNaqi?.get(f.properties.id) : undefined;
                return { color: pal().line, weight: 1, fillColor: n ? bandInfo(n.band).fill : pal().surface2, fillOpacity: n ? 0.42 : 0.2 };
              },
              onEachFeature: (f, layer) => {
                const n = data.wardNaqi?.get(f.properties.id);
                wardShapes.current.set(f.properties.id, layer as L.Path);
                layer.bindTooltip(`${esc(f.properties.name)}${n ? ` · NAQI ${n.value} ${bandInfo(n.band).label}` : ' · no index'}`, { sticky: true, className: 'vn-tip' });
                layer.on('click', () => selectRef.current({ kind: 'ward', id: f.properties.id }));
              },
            })
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.wards, data.wards, data.wardNaqi]);

  // Selected / focused ward outline.
  useEffect(() => {
    const key = selectedKey?.startsWith('ward:') ? selectedKey.slice(5) : focusWard;
    wardShapes.current.forEach((shape, id) => shape.setStyle({ color: id === key ? pal().text : pal().line, weight: id === key ? 2.5 : 1 }));
    if (focusWard && mapRef.current) {
      const shape = wardShapes.current.get(focusWard) as L.Polygon | undefined;
      if (shape) mapRef.current.fitBounds(shape.getBounds(), { maxZoom: 13, padding: [48, 48] });
    }
  }, [focusWard, selectedKey, data.wards, data.wardNaqi, visible.wards]);

  // ---------------------------------------------------------------- heatmap (interpolated grid)
  useEffect(() => {
    set(
      'heat',
      visible.heat && data.grid
        ? () => {
            const pts = data.grid!.features.map((f) => [f.geometry.coordinates[1], f.geometry.coordinates[0], Math.min(1, f.properties.value / 250)] as [number, number, number]);
            // Gradient stops are the AQI bands (data colour, §12.5), keyed to PM2.5 band edges over 250 µg/m³.
            const stops = [30, 60, 90, 120, 250];
            const gradient: Record<number, string> = { 0: BANDS[0].fill };
            stops.forEach((s, i) => (gradient[Math.min(1, s / 250)] = BANDS[i + 1].fill));
            return new HeatLayer(pts, { pane: 'heat', radius: 28, blur: 22, minOpacity: 0.25, max: 1, gradient }) as unknown as L.Layer;
          }
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.heat, data.grid]);

  // ---------------------------------------------------------------- hotspots
  useEffect(() => {
    set(
      'hotspots',
      visible.hotspots && data.hotspots
        ? () => {
            const g = L.featureGroup();
            for (const h of data.hotspots!) {
              const poly = L.geoJSON(h.polygon, {
                pane: 'hotspots',
                style: { color: pal().text, weight: h.severity === 'critical' ? 3 : 2, dashArray: h.severity === 'warning' ? '4 4' : undefined, fillColor: pal().text, fillOpacity: 0.06 },
              });
              poly.bindTooltip(`Hotspot · ${h.severity} · PM2.5 peak ${Math.round(h.peak_pm25)} µg/m³ · exposure priority ${h.exposure_priority.toFixed(2)}`, { sticky: true, className: 'vn-tip' });
              poly.on('click', () => selectRef.current({ kind: 'hotspot', hotspot: h }));
              poly.addTo(g);
            }
            return g;
          }
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.hotspots, data.hotspots]);

  // ---------------------------------------------------------------- OSM features
  useEffect(() => {
    for (const kind of ['industrial', 'construction'] as const) {
      const fc = data.features[kind];
      set(
        kind,
        visible[kind] && fc
          ? () =>
              L.geoJSON(fc, {
                pane: 'features',
                style: { color: pal().text2, weight: 1, fillColor: pal().text2, fillOpacity: kind === 'industrial' ? 0.22 : 0.12, dashArray: kind === 'construction' ? '3 3' : undefined },
                pointToLayer: (_f, ll) => L.circleMarker(ll, { pane: 'features', radius: 4, color: pal().text2, weight: 1, fillOpacity: 0.3 }),
                onEachFeature: (f, layer) => {
                  layer.bindTooltip(`${kind === 'industrial' ? 'Industrial area' : 'Construction site'}${f.properties.name ? ` · ${esc(f.properties.name)}` : ''}`, { sticky: true, className: 'vn-tip' });
                  layer.on('click', () => selectRef.current({ kind: 'feature', feature: f }));
                },
              })
          : null,
      );
    }
    for (const kind of ['school', 'hospital'] as const) {
      const fc = data.features[kind];
      set(
        kind,
        visible[kind] && fc
          ? () => {
              const cluster = new MarkerClusterGroup({
                showCoverageOnHover: false,
                maxClusterRadius: 48,
                iconCreateFunction: (c: { getChildCount: () => number }) =>
                  L.divIcon({ className: 'vn-cluster', iconSize: [30, 30], html: `<span>${c.getChildCount()}</span>` }),
              });
              const icon = glyphIcon(kind === 'school' ? 'S' : 'H', 'vn-site', 20);
              cluster.addLayers(
                fc.features
                  .filter((f) => f.geometry?.type === 'Point')
                  .map((f) => {
                    const [lng, lat] = (f.geometry as GeoJSON.Point).coordinates;
                    return L.marker([lat, lng], { icon, title: f.properties.name ?? (kind === 'school' ? 'School' : 'Hospital') })
                      .bindTooltip(`${kind === 'school' ? 'School' : 'Hospital'}${f.properties.name ? ` · ${esc(f.properties.name)}` : ''}`, { className: 'vn-tip' })
                      .on('click', () => selectRef.current({ kind: 'feature', feature: f }));
                  }),
              );
              return cluster as unknown as L.Layer;
            }
          : null,
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.industrial, visible.construction, visible.school, visible.hospital, data.features]);

  // ---------------------------------------------------------------- fires
  useEffect(() => {
    set(
      'fires',
      visible.fires && data.fires
        ? () => {
            const g = L.layerGroup();
            const icon = glyphIcon('▲', 'vn-fire', 22);
            for (const f of data.fires!)
              L.marker([f.lat, f.lng], { icon, title: 'Active fire' })
                .bindTooltip(`Active fire · ${f.confidence} confidence${f.frp !== undefined ? ` · ${f.frp} MW` : ''}`, { className: 'vn-tip' })
                .on('click', () => selectRef.current({ kind: 'fire', fire: f }))
                .addTo(g);
            return g;
          }
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.fires, data.fires]);

  // ---------------------------------------------------------------- stations
  useEffect(() => {
    set(
      'stations',
      visible.stations && data.stations
        ? () => {
            const g = L.layerGroup();
            for (const s of data.stations!)
              L.marker([s.lat, s.lng], { icon: stationIcon(s), title: s.name, keyboard: true })
                .bindTooltip(`${esc(s.name)}${s.naqi ? ` · NAQI ${s.naqi.value} ${bandInfo(s.naqi.band).label}` : ''}${s.is_simulated ? ' · Simulated' : ''}${s.health !== 'ok' ? ` · ${s.health}` : ''}`, {
                  className: 'vn-tip',
                })
                .on('click', () => selectRef.current({ kind: 'station', station: s }))
                .addTo(g);
            return g;
          }
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.stations, data.stations]);

  // ---------------------------------------------------------------- incidents
  useEffect(() => {
    set(
      'incidents',
      visible.incidents && data.incidents
        ? () => {
            const g = L.layerGroup();
            const icon = L.divIcon({ className: 'vn-inc', iconSize: [28, 28], iconAnchor: [14, 14], html: '<span aria-hidden="true">!</span>' });
            for (const i of data.incidents!)
              L.marker([i.lat, i.lng], { icon, title: 'Incident', zIndexOffset: 500 })
                .bindTooltip(`Incident · ${i.status.replace(/_/g, ' ')} · peak ${Math.round(i.peak_value)} µg/m³`, { className: 'vn-tip' })
                .on('click', () => selectRef.current({ kind: 'incident', incident: i }))
                .addTo(g);
            return g;
          }
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.incidents, data.incidents]);

  // ---------------------------------------------------------------- one-time pulse for a new incident (C2)
  useEffect(() => {
    const m = mapRef.current;
    if (!m || !pulse) return;
    const marker = L.marker([pulse.lat, pulse.lng], {
      interactive: false,
      icon: L.divIcon({ className: 'vn-pulse', iconSize: [96, 96], iconAnchor: [48, 48], html: '<span></span>' }),
      zIndexOffset: 1000,
    }).addTo(m);
    m.panTo([pulse.lat, pulse.lng], { animate: !reducedMotion });
    const t = setTimeout(() => {
      marker.remove();
      onPulseDone?.();
    }, 1800);
    return () => {
      clearTimeout(t);
      marker.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pulse?.id]);

  // ---------------------------------------------------------------- C10 plume cone: baseline vs with actions
  useEffect(() => {
    const p = data.plume;
    set(
      'scenario',
      visible.scenario && p
        ? () => {
            const g = L.featureGroup();
            const withActions = data.scenarioMode === 'actions';
            // Baseline outline always visible for comparison; the active scenario is filled.
            L.polygon(coneRing(p.cone), {
              pane: 'hotspots',
              color: pal().text,
              weight: 1.5,
              dashArray: withActions ? '4 4' : undefined,
              fillColor: p.baselineFill,
              fillOpacity: withActions ? 0 : 0.35,
              interactive: false,
              className: 'vn-plume',
            }).addTo(g);
            if (withActions)
              L.polygon(coneRing(p.cone, 1 - p.reduction * 0.6), { pane: 'hotspots', color: pal().accent, weight: 2, fillColor: p.withFill, fillOpacity: 0.35, className: 'vn-plume' })
                .bindTooltip(p.withLabel, { sticky: true, className: 'vn-tip' })
                .addTo(g);
            else g.eachLayer((l) => (l as L.Polygon).bindTooltip(p.label, { sticky: true, className: 'vn-tip' }));
            return g;
          }
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.scenario, data.plume, data.scenarioMode]);

  // ---------------------------------------------------------------- C11 population (neutral steps, never AQI colours)
  useEffect(() => {
    const pop = data.population;
    set(
      'population',
      visible.population && data.wards && pop?.size
        ? () => {
            const max = Math.max(...pop.values());
            return L.geoJSON(data.wards!, {
              pane: 'wards',
              style: (f) => {
                const v = f ? (pop.get(f.properties.id) ?? 0) : 0;
                return { color: pal().line, weight: 1, fillColor: pal().text, fillOpacity: 0.06 + 0.4 * (v / max) };
              },
              onEachFeature: (f, layer) => {
                const v = pop.get(f.properties.id);
                layer.bindTooltip(`${esc(f.properties.name)} · ${v ? `${Math.round(v / 1000)}k people` : 'population unknown'}`, { sticky: true, className: 'vn-tip' });
                layer.on('click', () => selectRef.current({ kind: 'ward', id: f.properties.id }));
              },
            });
          }
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.population, data.wards, data.population]);

  // ---------------------------------------------------------------- C11 500 m buffers around schools and hospitals
  useEffect(() => {
    set(
      'buffers',
      visible.buffers && (data.features.school || data.features.hospital)
        ? () => {
            const renderer = L.canvas({ padding: 0.2 });
            const g = L.layerGroup();
            for (const kind of ['school', 'hospital'] as const)
              for (const f of data.features[kind]?.features ?? [])
                if (f.geometry?.type === 'Point') {
                  const [lng, lat] = (f.geometry as GeoJSON.Point).coordinates;
                  L.circle([lat, lng], { radius: 500, renderer, color: pal().text2, weight: 0.6, fillColor: kind === 'school' ? pal().text : pal().text2, fillOpacity: 0.06, interactive: false }).addTo(g);
                }
            return g;
          }
        : null,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.buffers, data.features.school, data.features.hospital]);

  // ---------------------------------------------------------------- C11 hotspot movement trail
  useEffect(() => {
    const m = mapRef.current;
    if (!m) return;
    const trail = data.hotspotTrail;
    const g = L.layerGroup();
    if (visible.hotspots && trail)
      for (const pts of trail.values())
        if (pts.length > 1) {
          L.polyline(pts, { pane: 'hotspots', color: pal().text2, weight: 1.5, dashArray: '2 5', interactive: false }).addTo(g);
          pts.slice(0, -1).forEach((pt) => L.circleMarker(pt, { pane: 'hotspots', radius: 2.5, color: pal().text2, fillOpacity: 1, interactive: false }).addTo(g));
        }
    g.addTo(m);
    return () => {
      g.remove();
    };
  }, [visible.hotspots, data.hotspotTrail]);

  // ---------------------------------------------------------------- wind particles (leaflet-velocity needs a global L)
  useEffect(() => {
    if (!visible.wind || !data.wind || reducedMotion) {
      set('wind', null);
      return;
    }
    let cancelled = false;
    void (async () => {
      const w = window as unknown as { L?: Record<string, unknown> };
      // The plugin extends the global L. Leaflet's ES module namespace is frozen, so hand it a mutable copy.
      if (!w.L) w.L = { ...L };
      await import('leaflet-velocity/dist/leaflet-velocity.css');
      await import('leaflet-velocity');
      if (cancelled) return;
      const factory = w.L.velocityLayer as ((o: object) => L.Layer) | undefined;
      if (!factory) return;
      set('wind', () =>
        factory({
          data: data.wind,
          displayValues: false,
          pane: 'wind',
          maxVelocity: 8,
          velocityScale: 0.012,
          particleAge: 70,
          particleMultiplier: 1 / 700,
          lineWidth: 1.2,
          opacity: 0.4,
          colorScale: [pal().line, pal().text2, pal().text],
        }),
      );
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible.wind, data.wind, reducedMotion]);

  return <div ref={el} className="h-full w-full" role="region" aria-label="City map of Hyderabad" data-testid="city-map" />;
}
