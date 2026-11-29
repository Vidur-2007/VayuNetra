// Landing (D5, master §12.8): full-bleed 3D hero, five short sections, portal cards, footer.
import { lazy, Suspense, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useQuery } from '@tanstack/react-query';
import { motion, useReducedMotion } from 'motion/react';
import { PageTransition } from '@/design/components/PageTransition';
import { LanguageSwitch } from '@/design/components/LanguageSwitch';
import { Button } from '@/design/ui/button';
import { Card, CardContent, CardDescription, CardTitle } from '@/design/ui/card';
import { api, qk } from '@/lib/api/endpoints';
import { LANDING_INCIDENT } from '@/mocks/data/landingIncident';
import { WARDS } from '@/mocks/data/wards';
import { reveal, revealDelayed } from '@/design/motion';
import { CloudTexture } from './landing/CloudTexture';
import { useLenisScroll } from './landing/useLenisScroll';
import type { Naqi } from '@/contract/types';

const CityCloud = lazy(() => import('./landing/CityCloud'));

function detectWebGL(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return !!(window.WebGLRenderingContext && (canvas.getContext('webgl') || canvas.getContext('experimental-webgl')));
  } catch {
    return false;
  }
}

export default function Landing() {
  const { t } = useTranslation();
  const reducedMotion = useReducedMotion();
  const [webgl] = useState(detectWebGL);
  const [mobile, setMobile] = useState(false);
  useLenisScroll(!!reducedMotion);
  useEffect(() => {
    const check = () => setMobile(window.innerWidth < 768);
    check();
    window.addEventListener('resize', check);
    return () => window.removeEventListener('resize', check);
  }, []);

  const wardsQuery = useQuery({ queryKey: qk.airWards, queryFn: () => api.airWards() });
  const naqiByWard = useMemo(() => {
    const map = new Map<string, Naqi>();
    for (const row of wardsQuery.data ?? []) map.set(row.ward_id, row.naqi);
    return map;
  }, [wardsQuery.data]);
  const cityNaqi = useMemo(() => {
    const vals = [...naqiByWard.values()].map((n) => n.value);
    return vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : LANDING_INCIDENT.city_naqi;
  }, [naqiByWard]);

  const showCloud = webgl && !reducedMotion;

  return (
    <PageTransition>
      <main>
        <section className="vn-hero relative isolate flex min-h-[100dvh] flex-col overflow-hidden">
          <CloudTexture />
          {showCloud ? (
            <Suspense fallback={null}>
              <CityCloud wards={WARDS} naqiByWard={naqiByWard} windDeg={250} mobile={mobile} />
            </Suspense>
          ) : (
            <img
              src="/hero-fallback.jpg"
              alt=""
              aria-hidden
              fetchPriority="high"
              data-testid="hero-fallback"
              className="absolute inset-0 h-full w-full object-cover"
            />
          )}

          <div className="relative z-10 flex items-center justify-between px-6 py-5 sm:px-10">
            <span className="font-display text-lg font-semibold">{t('app.name')}</span>
            <LanguageSwitch />
          </div>

          <div className="relative z-10 mx-auto flex max-w-3xl flex-1 flex-col items-start justify-center gap-6 px-6 sm:px-10">
            <h1 className="font-display max-w-xl text-[34px] leading-[1.1] font-semibold sm:text-[48px] sm:leading-[1.08]">
              {t('landing.headline')}
            </h1>
            <p className="max-w-md text-base opacity-80 sm:text-lg">{t('landing.subhead')}</p>
            <Button asChild size="lg" data-testid="cta-open-map">
              <Link to="/authority">{t('landing.cta_open_map')}</Link>
            </Button>
          </div>
        </section>

        <LiveSection index={0} title={t('landing.sections.what_title')} value={`${cityNaqi}`} unit="NAQI" />
        <LiveSection index={1} title={t('landing.sections.where_title')} value={`${LANDING_INCIDENT.hotspot_count}`} unit="hotspots" />
        <LiveSection index={2} title={t('landing.sections.why_title')} value={LANDING_INCIDENT.leading_hypothesis} />
        <LiveSection index={3} title={t('landing.sections.next_title')} value={`${Math.round(LANDING_INCIDENT.episode_probability * 100)}%`} unit="episode probability" />
        <LiveSection index={4} title={t('landing.sections.do_title')} value={LANDING_INCIDENT.last_verified_action} />

        <section className="mx-auto grid max-w-3xl gap-4 px-6 py-16 sm:grid-cols-2 sm:px-10">
          <motion.div {...reveal}>
            <Card>
              <CardTitle>{t('landing.portals.citizen')}</CardTitle>
              <CardDescription>{t('landing.portals.citizen_desc')}</CardDescription>
              <CardContent>
                <Button asChild>
                  <Link to="/app/welcome">{t('landing.cta_open_app')}</Link>
                </Button>
              </CardContent>
            </Card>
          </motion.div>
          <motion.div {...revealDelayed(0.1)}>
            <Card>
              <CardTitle>{t('landing.portals.authority')}</CardTitle>
              <CardDescription>{t('landing.portals.authority_desc')}</CardDescription>
              <CardContent>
                <Button asChild variant="outline">
                  <Link to="/authority">{t('landing.portals.authority')}</Link>
                </Button>
              </CardContent>
            </Card>
          </motion.div>
        </section>

        <footer className="border-line mx-auto max-w-5xl border-t px-6 py-10 text-sm sm:px-10">
          <p className="text-text-2">{t('landing.footer.sources')}: OpenAQ · Open-Meteo (CAMS) · NASA FIRMS · OpenStreetMap</p>
          <p className="text-text-2 mt-1">{t('landing.footer.simulated_note')}</p>
        </footer>
      </main>
    </PageTransition>
  );
}

// Stripe pacing (design notes): one claim per section, generous vertical rhythm, alternating surface tone
// in place of a divider line (master §12.6: no borders by default). Revealed once as it scrolls into view.
// master §12.4: Geist Mono is for numbers; a sentence (the hypothesis, the verified action) reads as a
// statement in the display face instead, never in the monospace "number" voice.
const isNumeric = (value: string) => /^-?[\d.,%]+$/.test(value.trim());

function LiveSection({ index, title, value, unit }: { index: number; title: string; value: string; unit?: string }) {
  return (
    <section className={index % 2 === 1 ? 'bg-surface-2' : undefined}>
      <motion.div {...reveal} className="mx-auto flex max-w-2xl flex-col gap-3 px-6 py-20 sm:px-10 sm:py-28">
        <h2 className="font-display text-xl font-semibold sm:text-2xl">{title}</h2>
        {isNumeric(value) ? (
          <p className="font-mono tabular text-4xl leading-tight sm:text-5xl">
            {value}
            {unit && <span className="text-text-2 ml-2 font-sans text-base sm:text-lg">{unit}</span>}
          </p>
        ) : (
          <p className="font-display max-w-xl text-2xl leading-snug font-medium sm:text-3xl">{value}</p>
        )}
      </motion.div>
    </section>
  );
}
