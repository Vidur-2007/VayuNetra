// Landing (D5): opens with "The air, made visible" — a scroll track where a 3D VayuNetra sensor clears the smog
// over Hyderabad, names what it reads, sends an alert and stands watch at night — then continues into the
// particle morph, five-step story, "your street" forecast tool, people cards, live numbers and portals, and
// closes on a dark sheet. Every number comes from A (wards, NAQI, forecast, hotspots); nothing is invented.
import '@fontsource-variable/fraunces/full.css';
import '@fontsource-variable/manrope';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { useQuery } from '@tanstack/react-query';
import { motion, useInView, useReducedMotion } from 'motion/react';
import { PageTransition } from '@/design/components/PageTransition';
import { LanguageSwitch } from '@/design/components/LanguageSwitch';
import { api, qk } from '@/lib/api/endpoints';
import { bandForValue } from '@/lib/naqi/band';
import { reveal, revealDelayed } from '@/design/motion';
import type { Naqi } from '@/contract/types';
import { baseScene, useScene, type SceneState } from './landing/scene';
import { Morph } from './landing/Morph';
import { Story } from './landing/Story';
import { Street } from './landing/Street';
import { SensorTrack, type Featured } from './landing/SensorTrack';
import { PLACES, hourlySeries, useHourLabel } from './landing/streetData';
import { Scramble } from './landing/Scramble';
import { useLenisScroll } from './landing/useLenisScroll';
import './landing/landing.css';
import './landing/track.css';
import './landing/theme.css';

const SOURCES = ['CPCB', 'OpenAQ', 'Open-Meteo', 'CAMS', 'NASA FIRMS', 'OpenStreetMap', 'datameet'];
const ease = [0.16, 1, 0.3, 1] as const;

function detectWebGL(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return !!(window.WebGLRenderingContext && (canvas.getContext('webgl') || canvas.getContext('experimental-webgl')));
  } catch {
    return false;
  }
}

function SceneCanvas({ state, className, still, label }: { state: Partial<SceneState>; className?: string; still: boolean; label?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const target = useRef<SceneState>(baseScene(state));
  useScene(ref, target, still);
  return <canvas ref={ref} className={className} {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })} />;
}

function Logo() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M3 9c3-3 6 3 9 0s6 3 9 0" stroke="#2F6B4F" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M3 15c3-3 6 3 9 0s6 3 9 0" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

export default function Landing() {
  const { t } = useTranslation();
  const reduced = !!useReducedMotion();
  const navigate = useNavigate();
  const hourLabel = useHourLabel();
  const [webgl] = useState(detectWebGL);
  const [trackDark, setTrackDark] = useState(false);
  const [sectionDark, setSectionDark] = useState(false);
  useLenisScroll(reduced);

  // the nav turns light-on-dark over the night room, the morph and the closing sheet
  useEffect(() => {
    const onScroll = () => {
      const under = [...document.querySelectorAll<HTMLElement>('[data-dark]')].some((el) => {
        const r = el.getBoundingClientRect();
        return r.top <= 40 && r.bottom >= 40;
      });
      setSectionDark(under);
    };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const wardsGeo = useQuery({ queryKey: qk.wards, queryFn: ({ signal }) => api.wards(signal) });
  const airWards = useQuery({ queryKey: qk.airWards, queryFn: ({ signal }) => api.airWards(signal) });
  const hotspots = useQuery({ queryKey: qk.hotspots, queryFn: ({ signal }) => api.hotspots(signal) });

  const names = useMemo(() => {
    const m = new Map<string, string>(PLACES.map((p) => [p.id, p.name]));
    for (const f of wardsGeo.data?.features ?? []) if (f.properties.name) m.set(f.properties.id, f.properties.name);
    return m;
  }, [wardsGeo.data]);
  const wardName = (id: string) => names.get(id) ?? id;

  const naqiByWard = useMemo(() => {
    const m = new Map<string, Naqi>();
    for (const row of airWards.data ?? []) m.set(row.ward_id, row.naqi);
    return m;
  }, [airWards.data]);
  const worst = useMemo(() => {
    let w: { id: string; naqi: Naqi } | null = null;
    for (const [id, naqi] of naqiByWard) if (!w || naqi.value > w.naqi.value) w = { id, naqi };
    return w;
  }, [naqiByWard]);
  const cityNaqi = useMemo(() => {
    const vals = [...naqiByWard.values()].map((n) => n.value);
    return vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : null;
  }, [naqiByWard]);

  const peakWard = worst?.id ?? PLACES[0].id;
  const fq = { kind: 'ward' as const, id: peakWard, pollutant: 'naqi' };
  const peakForecast = useQuery({ queryKey: qk.forecast(fq), queryFn: ({ signal }) => api.forecast(fq, signal) });
  const series = useMemo(() => hourlySeries(peakForecast.data), [peakForecast.data]);
  const peak = useMemo(() => {
    if (!series) return undefined;
    const h = series.indexOf(Math.max(...series));
    return { h, v: series[h] };
  }, [series]);
  const best = useMemo(() => {
    if (!series) return undefined;
    let b = { h: 6, v: Infinity };
    for (let h = 5; h <= 21; h++) if (series[h] < b.v) b = { h, v: series[h] };
    return b;
  }, [series]);
  const horizon = peakForecast.data?.points.length ? Math.max(...peakForecast.data.points.map((p) => p.horizon_h)) + 1 : null;

  const featured: Featured | undefined = worst
    ? {
        ward: wardName(worst.id),
        value: Math.round(worst.naqi.value),
        band: worst.naqi.band ?? bandForValue(worst.naqi.value),
        sub: {
          pm25: worst.naqi.sub_indices?.pm25 !== undefined ? Math.round(worst.naqi.sub_indices.pm25) : undefined,
          pm10: worst.naqi.sub_indices?.pm10 !== undefined ? Math.round(worst.naqi.sub_indices.pm10) : undefined,
          no2: worst.naqi.sub_indices?.no2 !== undefined ? Math.round(worst.naqi.sub_indices.no2) : undefined,
        },
        peak,
        best,
      }
    : undefined;

  const bandName = (v: number) => t(`naqi_band.${bandForValue(v)}`);
  const chips = [
    cityNaqi !== null ? t('landing.story.chips.monitor', { value: cityNaqi, band: bandName(cityNaqi) }) : '',
    hotspots.data ? t('landing.story.chips.trace', { count: hotspots.data.length }) : '',
    peak ? t('landing.story.chips.forecast', { hour: hourLabel(peak.h), value: peak.v }) : '',
    t('landing.story.chips.act'),
    t('landing.story.chips.verify'),
  ];

  const [where, setWhere] = useState('');
  const onReport = (e: React.FormEvent) => {
    e.preventDefault();
    navigate(`/app/report?text=${encodeURIComponent(where)}`);
  };

  const still = reduced;
  const dark = trackDark || sectionDark;

  return (
    <>
      <header className={`nm-nav${dark ? ' dark' : ''}`}>
        <a className="nm-logo glassy" href="#air" aria-label={t('app.name')}>
          <Logo />
          <span className="nm-logo-text">{t('app.name')}</span>
        </a>
        <nav className="nm-links glassy" aria-label={t('landing.nav.label')}>
          <a href="#story">{t('landing.nav.how')}</a>
          <a href="#street">{t('landing.nav.street')}</a>
          <a href="#sheet">{t('landing.nav.report')}</a>
        </nav>
        <div className="nm-right">
          <LanguageSwitch className="nm-lang" />
          {/* The authority app carries the full feature set, so it is the primary (green) action. */}
          <Link className="nm-ghost nm-app" to="/app/welcome">
            {t('landing.open_app')}
          </Link>
          <a className="nm-cta" href="/authority/" data-testid="cta-open-map">
            {t('landing.portals.authority')} <span aria-hidden>↗</span>
          </a>
        </div>
      </header>
      <PageTransition>
        <div className="vnl">
          <main>
            <SensorTrack featured={featured} webgl={webgl} reduced={reduced} onDark={setTrackDark} />

            <div data-dark>
              <Morph webgl={webgl} reduced={reduced} />
            </div>

            <section className="vnl-wrap vnl-statement">
              <Statement still={still} />
            </section>

            <Story chips={chips} reduced={reduced} />

            <Street wards={wardsGeo.data} naqiByWard={naqiByWard} wardName={wardName} />

            <section className="vnl-wrap vnl-people">
              <motion.div {...reveal} className="vnl-people-head">
                <h2>
                  <Scramble text={t('landing.people.title')} />
                </h2>
                <p>{t('landing.people.body')}</p>
              </motion.div>
              <div className="vnl-cards">
                {(['c1', 'c2', 'c3'] as const).map((c, i) => (
                  <motion.article key={c} {...revealDelayed(i * 0.08)} className={`vnl-card vnl-${c}`}>
                    <div>
                      <h3>{t(`landing.people.${c}.t`)}</h3>
                      <p>{t(`landing.people.${c}.d`)}</p>
                    </div>
                    <CardArt kind={c} />
                  </motion.article>
                ))}
              </div>
              <div className="vnl-nums">
                <Ticker value={wardsGeo.data?.features.length} label={t('landing.nums.wards')} />
                <Ticker value={horizon ?? undefined} label={t('landing.nums.horizon')} />
                <Ticker value={SOURCES.length} label={t('landing.nums.sources')} />
                <Ticker value={3} label={t('landing.nums.langs')} />
              </div>
              <div className="vnl-marquee" aria-label={`${t('landing.footer.sources')}: ${SOURCES.join(', ')}`}>
                <div className="vnl-mq" aria-hidden>
                  {[...SOURCES, ...SOURCES].map((s, i) => (
                    <span key={i}>{s}</span>
                  ))}
                </div>
              </div>
            </section>

            <section className="vnl-wrap vnl-portals">
              <motion.div {...reveal} className="vnl-portal">
                <h3>{t('landing.portals.citizen')}</h3>
                <p>{t('landing.portals.citizen_desc')}</p>
                <Link className="vnl-btn" to="/app/welcome">
                  {t('landing.cta_open_app')} <i aria-hidden>↗</i>
                </Link>
              </motion.div>
              <motion.div {...revealDelayed(0.1)} className="vnl-portal vnl-portal-ink">
                <h3>{t('landing.portals.authority_title')}</h3>
                <p>{t('landing.portals.authority_desc')}</p>
                <a className="vnl-btn vnl-btn-light" href="/authority/">
                  {t('landing.portals.authority')} <i aria-hidden>↗</i>
                </a>
              </motion.div>
            </section>
          </main>

          <footer id="sheet" className="nm-sheet" data-dark>
            <div className="sheet-grid">
              <div>
                <span className="badge2">
                  <i />
                  {t('landing.sheet.badge')}
                </span>
                <blockquote className="serif">
                  {t('landing.sheet.quote_1')} <span>{t('landing.sheet.quote_2')}</span>
                </blockquote>
                <p className="lead">{t('landing.subhead')}</p>
              </div>
              <motion.form className="nm-form" onSubmit={onReport} initial={reduced ? false : { opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0, transition: { duration: 0.9, ease } }} viewport={{ once: true, amount: 0.3 }}>
                <p className="ttl">{t('landing.cta.title')}</p>
                <p className="sub">{t('landing.cta.body')}</p>
                <div className="row2">
                  <div className="f">
                    <label htmlFor="vnl-where">{t('landing.cta.label')}</label>
                    <input id="vnl-where" value={where} onChange={(e) => setWhere(e.target.value)} placeholder={t('landing.cta.placeholder')} />
                  </div>
                  <button className="nm-cta" type="submit">
                    {t('landing.cta.send')}
                  </button>
                </div>
                <p className="priv">{t('landing.cta.note')}</p>
              </motion.form>
            </div>
            <div className="ft">
              <div>
                <div className="brand">
                  <Logo />
                  {t('app.name')}
                </div>
                <span>{t('landing.sheet.about')}</span>
              </div>
              <div>
                <h4>{t('landing.sheet.product')}</h4>
                <a href="#story">{t('landing.nav.how')}</a>
                <a href="#street">{t('landing.nav.street')}</a>
                <Link to="/app/welcome">{t('landing.portals.citizen')}</Link>
                <a href="/authority/">{t('landing.portals.authority')}</a>
              </div>
              <div>
                <h4>{t('landing.footer.sources')}</h4>
                <span>CPCB · OpenAQ</span>
                <span>Open-Meteo (CAMS)</span>
                <span>NASA FIRMS · OpenStreetMap</span>
              </div>
              <div>
                <h4>{t('landing.sheet.city')}</h4>
                <span>{t('landing.footer.pilot')}</span>
                <span>{t('landing.sheet.langs')}</span>
              </div>
            </div>
            <Wordmark text={t('app.name')} reduced={reduced} />
            <div className="legal">
              <span>© 2026 VayuNetra · {t('landing.footer.simulated_note')}</span>
              <LanguageSwitch className="nm-lang nm-lang-dark" />
            </div>
          </footer>
        </div>
      </PageTransition>
    </>
  );
}

function Statement({ still }: { still: boolean }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLParagraphElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.4 });
  const parts = [t('landing.statement.p1'), t('landing.statement.p2'), t('landing.statement.p3')];
  const scenes: Partial<SceneState>[] = [
    { sensors: 1, plume: 0.3, haze: 0.35 },
    { plume: 1, traj: 1, haze: 0.6 },
    { plume: 0.3, haze: 0.1 },
  ];
  return (
    <p ref={ref} className="vnl-stmt" aria-label={parts.join(' ')}>
      {parts.map((p, i) => (
        <span key={i} aria-hidden>
          <motion.span className="vnl-w" initial={{ opacity: 0.12 }} animate={inView ? { opacity: 1, transition: { duration: 0.6, delay: i * 0.25 } } : undefined}>
            {p}
          </motion.span>{' '}
          <motion.span className="vnl-inline" initial={{ width: 0 }} animate={inView ? { width: 'var(--iw)', transition: { duration: 1, ease, delay: 0.2 + i * 0.15 } } : undefined}>
            <SceneCanvas className="vnl-fill" state={scenes[i]} still={still} />
          </motion.span>{' '}
        </span>
      ))}
    </p>
  );
}

function Ticker({ value, label }: { value?: number; label: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.8 });
  const digits = value === undefined ? ['–'] : String(value).split('');
  return (
    <div ref={ref}>
      <b className="vnl-mono" aria-label={value === undefined ? '–' : String(value)}>
        {digits.map((d, i) =>
          /\d/.test(d) ? (
            <span className="vnl-dcol" key={i} aria-hidden>
              <span style={{ transform: `translateY(${inView ? -10 * +d : 0}%)`, transitionDelay: `${i * 0.15}s` }}>
                {Array.from({ length: 10 }, (_, k) => (
                  <i key={k}>{k}</i>
                ))}
              </span>
            </span>
          ) : (
            <span key={i} aria-hidden>
              {d}
            </span>
          ),
        )}
      </b>
      <span>{label}</span>
    </div>
  );
}

function Wordmark({ text, reduced }: { text: string; reduced: boolean }) {
  return (
    <div className="vnl-wordmark" aria-hidden>
      {[...text].map((ch, i) => (
        <motion.span key={i} initial={reduced ? false : { y: '100%' }} whileInView={{ y: 0, transition: { duration: 1.2, ease, delay: i * 0.04 } }} viewport={{ once: true }}>
          {ch}
        </motion.span>
      ))}
    </div>
  );
}

function CardArt({ kind }: { kind: 'c1' | 'c2' | 'c3' }) {
  if (kind === 'c1')
    return (
      <svg viewBox="0 0 300 150" aria-hidden>
        <path d="M0 120 Q80 100 150 112 T300 104 V150 H0Z" fill="#B9C7B6" />
        <circle cx="240" cy="40" r="18" fill="#fff" />
        <g stroke="#16191B" strokeWidth="3" strokeLinecap="round" fill="none">
          <circle cx="110" cy="58" r="7" fill="#16191B" />
          <path d="M110 66 L106 92 M106 92 L96 114 M106 92 L118 112 M108 74 L94 86 M108 74 L124 80" />
        </g>
      </svg>
    );
  if (kind === 'c2')
    return (
      <svg viewBox="0 0 300 150" aria-hidden>
        <rect x="70" y="60" width="160" height="80" fill="#ECE9E2" />
        <path d="M60 64 L150 20 L240 64Z" fill="#16191B" />
        <rect x="136" y="98" width="28" height="42" fill="#2F5BD9" />
        <g fill="#fff">
          <rect x="88" y="78" width="26" height="20" />
          <rect x="186" y="78" width="26" height="20" />
        </g>
        <rect x="148" y="2" width="3" height="22" fill="#16191B" />
        <rect x="151" y="4" width="18" height="10" fill="#F29C33" />
      </svg>
    );
  return (
    <svg viewBox="0 0 300 150" aria-hidden>
      <rect x="40" y="30" width="160" height="44" rx="10" fill="#2A3035" />
      <rect x="56" y="46" width="110" height="6" rx="3" fill="#9AA4AA" />
      <rect x="56" y="58" width="70" height="6" rx="3" fill="#5D666B" />
      <rect x="100" y="88" width="160" height="44" rx="10" fill="#F5F3EE" />
      <rect x="116" y="104" width="120" height="6" rx="3" fill="#16191B" />
      <rect x="116" y="116" width="60" height="6" rx="3" fill="#55A84F" />
    </svg>
  );
}
