// Evidence mini-map (C3): the incident and every evidence item that has coordinates; the focused one is centred.
import { useEffect, useRef } from 'react';
import * as L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { Evidence } from '@/contract/types';

const TILE_URL = import.meta.env.VITE_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';

interface Props {
  center: { lat: number; lng: number };
  evidence: Evidence[];
  focused: string | null;
  onFocus: (id: string) => void;
}

export default function EvidenceMap({ center, evidence, focused, onFocus }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const markers = useRef(new Map<string, L.Marker>());
  const focusRef = useRef(onFocus);
  focusRef.current = onFocus;

  useEffect(() => {
    if (!el.current || map.current) return;
    const m = L.map(el.current, { zoomControl: false, attributionControl: true, scrollWheelZoom: false }).setView([center.lat, center.lng], 13);
    L.control.zoom({ position: 'topright' }).addTo(m);
    L.tileLayer(TILE_URL, { maxZoom: 18, className: 'vn-tiles', attribution: '© OpenStreetMap' }).addTo(m);
    L.marker([center.lat, center.lng], {
      interactive: false,
      icon: L.divIcon({ className: 'vn-inc', iconSize: [28, 28], iconAnchor: [14, 14], html: '<span aria-hidden="true">!</span>' }),
    }).addTo(m);
    map.current = m;
    return () => {
      m.remove();
      map.current = null;
      markers.current.clear();
    };
  }, [center.lat, center.lng]);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    markers.current.forEach((mk) => mk.remove());
    markers.current.clear();
    const pts = evidence.filter((e) => e.lat !== undefined && e.lng !== undefined);
    pts.forEach((e) => {
      const mk = L.marker([e.lat!, e.lng!], {
        title: e.summary,
        icon: L.divIcon({ className: 'vn-ev', iconSize: [30, 22], iconAnchor: [15, 11], html: `<span>${e.id.replace('ev_', '')}</span>` }),
      })
        .bindTooltip(e.summary, { className: 'vn-tip' })
        .on('click', () => focusRef.current(e.id))
        .addTo(m);
      markers.current.set(e.id, mk);
    });
    if (pts.length) m.fitBounds(L.latLngBounds([[center.lat, center.lng], ...pts.map((e) => [e.lat!, e.lng!] as L.LatLngTuple)]), { padding: [28, 28], maxZoom: 14 });
  }, [evidence, center.lat, center.lng]);

  useEffect(() => {
    markers.current.forEach((mk, id) => mk.getElement()?.classList.toggle('is-focused', id === focused));
    const mk = focused ? markers.current.get(focused) : undefined;
    if (mk && map.current) map.current.panTo(mk.getLatLng());
  }, [focused, evidence]);

  return <div ref={el} className="isolate h-full min-h-[240px] w-full rounded-[18px]" role="region" aria-label="Evidence locations" data-testid="evidence-map" />;
}
