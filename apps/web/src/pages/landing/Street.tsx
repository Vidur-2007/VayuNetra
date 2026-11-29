// "Your street, right now": pick a ward and an activity, slide the hour; the advice and the best two-hour
// window come from the ward's real NAQI forecast (A's /forecast, pollutant=naqi). The map beside it plots
// every GHMC ward (its real boundary, or its centroid in mock data), coloured by its current NAQI band.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useQuery } from '@tanstack/react-query';
import { motion, useReducedMotion } from 'motion/react';
import { api, qk, type LngLat, type WardsGeoJSON } from '@/lib/api/endpoints';
import { BAND_COLORS, bandForValue } from '@/lib/naqi/band';
import { reveal } from '@/design/motion';
import type { Naqi } from '@/contract/types';
import { PLACES, hourlySeries, useHourLabel, wardCentre, wardRings } from './streetData';

const ACTIVITIES = { walk: 150, run: 100, commute: 200, school: 120 } as const;
type Activity = keyof typeof ACTIVITIES;

function bestWindow(series: number[], limit: number) {
  let best = { h: 5, v: Infinity };
  for (let h = 5; h <= 21; h++) {
    const v = (series[h] + series[h + 1]) / 2;
    if (v < best.v) best = { h, v };
  }
  return { ...best, ok: best.v <= limit };
}

export function Street({ wards, naqiByWard, wardName }: { wards?: WardsGeoJSON; naqiByWard: Map<string, Naqi>; wardName: (id: string) => string }) {
  const { t } = useTranslation();
  const hourLabel = useHourLabel();
  const [place, setPlace] = useState(PLACES[0].id);
  const [act, setAct] = useState<Activity>('walk');
  const [hour, setHour] = useState(7);
  const q = { kind: 'ward' as const, id: place, pollutant: 'naqi' };
  const fc = useQuery({ queryKey: qk.forecast(q), queryFn: ({ signal }) => api.forecast(q, signal) });
  const series = useMemo(() => hourlySeries(fc.data), [fc.data]);
  const limit = ACTIVITIES[act];
  const value = series?.[hour];
  const band = value !== undefined ? bandForValue(value) : undefined;
  const win = series ? bestWindow(series, limit) : null;
  const place_ = wardName(place);
  const actName = t(`landing.street.acts.${act}`).toLowerCase();

  let advice = t('landing.street.loading');
  if (fc.isError || (fc.isSuccess && !series)) advice = t('landing.street.unavailable');
  else if (series && value !== undefined && win)
    advice =
      value <= limit
        ? t('landing.street.advice_ok', { hour: hourLabel(hour), act: actName, place: place_ })
        : win.ok
          ? t('landing.street.advice_move', { hour: hourLabel(win.h), act: actName, pct: Math.max(1, Math.round((1 - win.v / value) * 100)) })
          : t('landing.street.advice_none', { place: place_ });

  return (
    <section id="street" className="vnl-wrap vnl-street-sec">
      <div className="vnl-street">
        <motion.div {...reveal} className="vnl-street-copy">
          <h2>{t('landing.street.title')}</h2>
          <p>{t('landing.street.body')}</p>
          <div className="vnl-choices" role="group" aria-label={t('landing.street.place')}>
            {PLACES.map((p) => (
              <button key={p.id} type="button" aria-pressed={place === p.id} onClick={() => setPlace(p.id)}>
                {wardName(p.id)}
              </button>
            ))}
          </div>
          <div className="vnl-choices" role="group" aria-label={t('landing.street.activity')}>
            {(Object.keys(ACTIVITIES) as Activity[]).map((a) => (
              <button key={a} type="button" aria-pressed={act === a} onClick={() => setAct(a)}>
                {t(`landing.street.acts.${a}`)}
              </button>
            ))}
          </div>
          <div className="vnl-field">
            <label htmlFor="vnl-hour">
              {t('landing.street.when')} <b className="vnl-mono">{hourLabel(hour)}</b>
            </label>
            <input id="vnl-hour" type="range" min={5} max={22} value={hour} onChange={(e) => setHour(+e.target.value)} />
          </div>
          <div className="vnl-result">
            <span className="vnl-big vnl-mono" data-testid="street-naqi">
              {value ?? '–'}
            </span>
            <div>
              {band && (
                <span className="vnl-band" style={{ '--b': BAND_COLORS[band].fill } as React.CSSProperties}>
                  {t(`naqi_band.${band}`)}
                </span>
              )}
              <br />
              <small>{t('landing.street.at_hour')}</small>
            </div>
            <small className="vnl-result-win">
              {t('landing.street.best')}{' '}
              <b className="vnl-mono">{win ? `${hourLabel(win.h)} – ${hourLabel(win.h + 2)}` : '–'}</b>
            </small>
          </div>
          {series && <Spark series={series} hour={hour} limit={limit} />}
          <p className="vnl-advice" aria-live="polite" data-testid="street-advice">
            {advice}
          </p>
          <p className="vnl-note">{t('landing.street.source_note')}</p>
          <Link className="vnl-btn" to="/app/welcome" style={{ width: 'fit-content' }}>
            {t('landing.street.alerts_cta')} <i aria-hidden>↗</i>
          </Link>
        </motion.div>
        <motion.div {...reveal} className="vnl-map">
          <WardMap wards={wards} naqiByWard={naqiByWard} selected={place} label={place_} ariaLabel={t('landing.street.map_label')} />
        </motion.div>
      </div>
    </section>
  );
}

function Spark({ series, hour, limit }: { series: number[]; hour: number; limit: number }) {
  const W = 300;
  const H = 56;
  const max = Math.max(...series, limit) * 1.05;
  const min = Math.min(...series, limit) * 0.9;
  const y = (v: number) => H - ((v - min) / (max - min || 1)) * H;
  const pts = series.map((v, i) => `${(i / 23) * W},${y(v)}`).join(' ');
  return (
    <svg className="vnl-spark" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden>
      <line x1="0" x2={W} y1={y(limit)} y2={y(limit)} stroke="#5D666B" strokeDasharray="3 4" />
      <polyline points={pts} fill="none" stroke="#16191B" strokeWidth="1.6" />
      <circle cx={(hour / 23) * W} cy={y(series[hour])} r="4" fill={BAND_COLORS[bandForValue(series[hour])].fill} stroke="#F5F3EE" strokeWidth="2" />
    </svg>
  );
}

// Rough real geography for orientation: Hussain Sagar, the Musi, and the Outer Ring Road.
const LAKE: LngLat = [78.4738, 17.4239];
const MUSI: LngLat[] = [
  [78.3, 17.36],
  [78.4, 17.375],
  [78.47, 17.37],
  [78.53, 17.375],
  [78.6, 17.4],
];

function WardMap({ wards, naqiByWard, selected, label, ariaLabel }: { wards?: WardsGeoJSON; naqiByWard: Map<string, Naqi>; selected: string; label: string; ariaLabel: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const reduced = useReducedMotion();
  useEffect(() => {
    const cv = ref.current;
    const ctx = cv?.getContext('2d');
    if (!cv || !ctx) return;
    const feats = (wards?.features ?? []).map((f) => ({ id: f.properties.id, rings: wardRings(f.geometry), centre: wardCentre(f.geometry) }));
    let w = 0;
    let h = 0;
    // Frame the whole city (inside the Outer Ring Road) plus every ward vertex, so the map reads as
    // Hyderabad whether A serves real boundaries or the mock serves a few centroids.
    const b = { x0: 78.28, x1: 78.66, y0: 17.22, y1: 17.6 };
    const grow = ([lng, lat]: LngLat) => {
      if (!Number.isFinite(lng) || !Number.isFinite(lat)) return;
      b.x0 = Math.min(b.x0, lng);
      b.x1 = Math.max(b.x1, lng);
      b.y0 = Math.min(b.y0, lat);
      b.y1 = Math.max(b.y1, lat);
    };
    for (const f of feats) {
      if (f.centre) grow(f.centre);
      for (const r of f.rings) r.forEach(grow);
    }
    const proj = ([lng, lat]: LngLat): [number, number] => {
      const pad = 0.06;
      const sx = (w * (1 - 2 * pad)) / (b.x1 - b.x0 || 1);
      const sy = (h * (1 - 2 * pad)) / (b.y1 - b.y0 || 1);
      const s = Math.min(sx, sy);
      const cx = (b.x0 + b.x1) / 2;
      const cy = (b.y0 + b.y1) / 2;
      return [w / 2 + (lng - cx) * s, h / 2 - (lat - cy) * s];
    };
    // The city layer is static: draw it once per size/data change into an offscreen canvas, then each
    // animation frame only blits it and redraws the marching selection box.
    const base = document.createElement('canvas');
    const bctx = base.getContext('2d');
    let sel: [number, number] | null = null;
    const drawBase = (dpr: number) => {
      if (!bctx || !w) return;
      base.width = w * dpr;
      base.height = h * dpr;
      const c = bctx;
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      c.fillStyle = '#ECE6DA';
      c.fillRect(0, 0, w, h);
      c.strokeStyle = 'rgba(30,29,26,.05)';
      c.lineWidth = 1;
      for (let x = 0; x < w; x += 24) {
        c.beginPath();
        c.moveTo(x + 0.5, 0);
        c.lineTo(x + 0.5, h);
        c.stroke();
      }
      for (let y = 0; y < h; y += 24) {
        c.beginPath();
        c.moveTo(0, y + 0.5);
        c.lineTo(w, y + 0.5);
        c.stroke();
      }
      const [ox, oy] = proj([78.47, 17.4]);
      const [rx] = proj([78.47 + 0.21, 17.4]);
      const [, ry] = proj([78.47, 17.4 + 0.19]);
      c.strokeStyle = 'rgba(30,29,26,.28)';
      c.lineWidth = 2;
      c.beginPath();
      c.ellipse(ox, oy, Math.abs(rx - ox), Math.abs(oy - ry), -0.1, 0, 7);
      c.stroke();
      sel = null;
      // Ward boundaries, filled by band (real data); centroid dots (mock data / Point wards).
      for (const f of feats) {
        const n = naqiByWard.get(f.id);
        const fill = n ? BAND_COLORS[n.band ?? bandForValue(n.value)].fill : null;
        if (f.rings.length) {
          c.beginPath();
          for (const r of f.rings) r.forEach((pt, i) => (i ? c.lineTo(...proj(pt)) : c.moveTo(...proj(pt))));
          c.closePath();
          c.globalAlpha = fill ? 0.62 : 0.18;
          c.fillStyle = fill ?? '#6B655B';
          c.fill();
          c.globalAlpha = 1;
          c.strokeStyle = 'rgba(243,239,231,.9)';
          c.lineWidth = 0.8;
          c.stroke();
        } else if (f.centre) {
          const [x, y] = proj(f.centre);
          c.beginPath();
          c.arc(x, y, 5.5, 0, 7);
          if (fill) {
            c.fillStyle = fill;
            c.fill();
            c.strokeStyle = '#F3EFE7';
            c.lineWidth = 1.5;
          } else {
            c.strokeStyle = 'rgba(30,29,26,.35)';
            c.lineWidth = 1.2;
          }
          c.stroke();
        }
        if (f.id === selected && f.centre) sel = proj(f.centre);
      }
      c.strokeStyle = 'rgba(47,107,79,.55)';
      c.lineWidth = 3;
      c.beginPath();
      MUSI.map(proj).forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
      c.stroke();
      const [lx, ly] = proj(LAKE);
      c.fillStyle = 'rgba(47,107,79,.25)';
      c.beginPath();
      c.ellipse(lx, ly, 14, 10, 0.4, 0, 7);
      c.fill();
    };
    const draw = (dash: number) => {
      if (!w) return;
      ctx.drawImage(base, 0, 0, w, h);
      if (sel) {
        const bw = Math.min(150, w * 0.24);
        const bh = Math.min(120, h * 0.26);
        const [x, y] = sel;
        ctx.setLineDash([5, 5]);
        ctx.lineDashOffset = -dash;
        ctx.strokeStyle = '#1E1D1A';
        ctx.lineWidth = 1.4;
        ctx.strokeRect(x - bw / 2, y - bh / 2, bw, bh);
        ctx.setLineDash([]);
        ctx.font = '600 12px "Manrope Variable", system-ui, sans-serif';
        const tw = ctx.measureText(label).width + 16;
        ctx.fillStyle = '#F3EFE7';
        ctx.fillRect(x - bw / 2, y - bh / 2 - 26, tw, 22);
        ctx.fillStyle = '#1E1D1A';
        ctx.fillText(label, x - bw / 2 + 8, y - bh / 2 - 11);
      }
    };
    const resize = () => {
      const r = cv.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      cv.width = r.width * dpr;
      cv.height = r.height * dpr;
      w = r.width;
      h = r.height;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      drawBase(dpr);
      draw(0);
    };
    const ro = new ResizeObserver(resize);
    ro.observe(cv);
    resize();
    let visible = false;
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(cv);
    let raf = 0;
    const loop = (ms: number) => {
      if (visible) draw((ms / 1000) * 12);
      raf = requestAnimationFrame(loop);
    };
    if (!reduced) raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
    };
  }, [wards, naqiByWard, selected, label, reduced]);
  return <canvas ref={ref} className="vnl-fill" role="img" aria-label={ariaLabel} />;
}
