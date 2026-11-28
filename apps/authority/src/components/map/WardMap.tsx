// Base Leaflet map with the ward NAQI choropleth and stations (C1 adds the remaining layers, drawer and pulse).
// Lazy-loaded with the City Map page so Leaflet stays out of the first chunk (§12.10).
import { useEffect, useRef } from 'react';
import * as L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { Station } from '@/contract/types';
import type { WardCollection, WardNaqi } from '@/lib/api/endpoints';
import { bandFor, bandInfo } from '@/lib/naqi';

const TILE_URL = import.meta.env.VITE_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const HYDERABAD: L.LatLngTuple = [17.405, 78.47];

interface Props {
  wards?: WardCollection;
  wardNaqi?: WardNaqi[];
  stations?: Station[];
  focusWard?: string | null;
  onWardClick?: (wardId: string) => void;
}

export default function WardMap({ wards, wardNaqi, stations, focusWard, onWardClick }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const wardLayer = useRef<L.GeoJSON | null>(null);
  const stationLayer = useRef<L.LayerGroup | null>(null);
  const clickRef = useRef(onWardClick);
  clickRef.current = onWardClick;

  useEffect(() => {
    if (!el.current || map.current) return;
    const m = L.map(el.current, { zoomControl: false, attributionControl: true, preferCanvas: true }).setView(HYDERABAD, 11);
    L.control.zoom({ position: 'topright' }).addTo(m); // Jakob's law: map controls top-right (§12.3)
    L.tileLayer(TILE_URL, { maxZoom: 18, className: 'vn-tiles', attribution: '© OpenStreetMap contributors' }).addTo(m);
    map.current = m;
    return () => {
      m.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m || !wards) return;
    wardLayer.current?.remove();
    const byWard = new Map(wardNaqi?.map((w) => [w.ward_id, w.naqi]));
    wardLayer.current = L.geoJSON(wards, {
      style: (f) => {
        const n = f ? byWard.get(f.properties.id) : undefined;
        const fill = n ? bandInfo(n.band).fill : 'transparent';
        return { color: '#283035', weight: 1, fillColor: fill, fillOpacity: n ? 0.45 : 0 };
      },
      onEachFeature: (f, layer) => {
        const n = byWard.get(f.properties.id);
        const b = n ? bandFor(n.value) : null;
        layer.bindTooltip(`${f.properties.name}${n && b ? ` · NAQI ${n.value} ${b.label}` : ''}`, { sticky: true, className: 'vn-tip' });
        layer.on('click', () => clickRef.current?.(f.properties.id));
      },
    }).addTo(m);
  }, [wards, wardNaqi]);

  useEffect(() => {
    const m = map.current;
    if (!m || !stations) return;
    stationLayer.current?.remove();
    const g = L.layerGroup();
    for (const s of stations) {
      const sim = s.is_simulated;
      L.circleMarker([s.lat, s.lng], { radius: 5, color: '#E9E7E2', weight: 1.5, fillColor: sim ? '#161A1D' : '#E9E7E2', fillOpacity: 1, dashArray: sim ? '2 2' : undefined })
        .bindTooltip(`${s.name}${sim ? ' · Simulated' : ''} · ${s.health}`, { className: 'vn-tip' })
        .addTo(g);
    }
    g.addTo(m);
    stationLayer.current = g;
  }, [stations]);

  useEffect(() => {
    const m = map.current;
    if (!m || !focusWard || !wardLayer.current) return;
    wardLayer.current.eachLayer((l) => {
      const f = (l as L.GeoJSON & { feature?: GeoJSON.Feature<GeoJSON.Geometry, { id: string }> }).feature;
      if (f?.properties.id === focusWard) m.fitBounds((l as L.Polygon).getBounds(), { maxZoom: 13, padding: [40, 40] });
    });
  }, [focusWard, wards]);

  return <div ref={el} className="h-full w-full" role="region" aria-label="City map of Hyderabad with ward air quality" data-testid="city-map" />;
}
