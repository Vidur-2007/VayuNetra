// My Air (D2, master §12.8): big NAQI, forecast strip, best time outside, precautions, cigarette-equivalent,
// nearby hotspots, "Turn on alerts". One primary action: Turn on alerts.
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { PageTransition } from '@/design/components/PageTransition';
import { BigNaqi } from '@/design/components/BigNaqi';
import { ForecastStrip } from '@/design/components/ForecastStrip';
import { OriginBadge } from '@/design/components/OriginBadge';
import { ErrorState, LoadingSkeleton, StaleBanner } from '@/design/components/StateViews';
import { Button } from '@/design/ui/button';
import { Card } from '@/design/ui/card';
import { api, qk } from '@/lib/api/endpoints';
import { usePrefs } from '@/lib/prefs/store';
import { cigaretteEquivalent } from '@/lib/naqi/band';
import { WARDS } from '@/mocks/data/wards';
import { fadeUp } from '@/design/motion';
import { readLastAirNow, writeLastAirNow } from '@/lib/pwa/lastNaqi';
import { subscribeToPush } from '@/lib/pwa/push';
import type { AirNow } from '@/contract/types';

export default function MyAir() {
  const { t } = useTranslation();
  const prefs = usePrefs();
  const wardId = prefs.ward_id ?? WARDS[0].id;

  const airNow = useQuery({ queryKey: qk.airNow({ ward_id: wardId }), queryFn: () => api.airNow({ ward_id: wardId }) });
  const forecast = useQuery({ queryKey: qk.forecast({ kind: 'ward', id: wardId }), queryFn: () => api.forecast({ kind: 'ward', id: wardId }) });
  const hotspots = useQuery({ queryKey: qk.hotspots, queryFn: () => api.hotspots() });
  const [pushNote, setPushNote] = useState<string | null>(null);

  useEffect(() => {
    if (airNow.data) writeLastAirNow(wardId, airNow.data);
  }, [airNow.data, wardId]);

  async function turnOnAlerts() {
    prefs.set({ alerts_opt_in: true });
    const result = await subscribeToPush();
    if (result === 'denied') setPushNote(t('my_air.push_denied'));
    else if (result === 'subscribed') setPushNote(t('my_air.push_subscribed'));
    // 'unsupported' / 'no-vapid-key': the opt-in preference is still saved; no error shown — there is
    // nothing the citizen did wrong, the device or the backend just isn't ready for push yet.
  }

  if (airNow.isPending) {
    return (
      <PageTransition>
        <main className="mx-auto max-w-2xl px-6 py-8">
          <LoadingSkeleton rows={4} />
        </main>
      </PageTransition>
    );
  }

  let data: AirNow | undefined = airNow.data;
  let stale = false;
  if ((airNow.isError || !airNow.data) && typeof navigator !== 'undefined' && !navigator.onLine) {
    const cached = readLastAirNow(wardId);
    if (cached) {
      data = cached;
      stale = true;
    }
  }

  if (!data) {
    return (
      <PageTransition>
        <main className="mx-auto max-w-2xl px-6 py-8">
          <ErrorState error={airNow.error} onRetry={() => airNow.refetch()} />
        </main>
      </PageTransition>
    );
  }

  const naqi = data.naqi;
  const cig = data.cigarettes_equiv ?? cigaretteEquivalent(naqi.value);

  return (
    <PageTransition>
      <main className="mx-auto flex max-w-2xl flex-col gap-6 px-6 py-8">
        <h1 className="font-display text-[28px] leading-[34px] font-semibold">{t('my_air.title')}</h1>

        {stale && <StaleBanner />}

        <motion.div initial="initial" animate="animate" variants={fadeUp}>
          <Card>
            <BigNaqi naqi={naqi} />
          </Card>
        </motion.div>

        <motion.div initial="initial" animate="animate" variants={fadeUp} transition={{ delay: 0.05 }}>
          <Card>
            {forecast.isPending && <LoadingSkeleton rows={2} />}
            {forecast.isError && <ErrorState error={forecast.error} onRetry={() => forecast.refetch()} compact />}
            {forecast.data && <ForecastStrip forecast={forecast.data} />}
          </Card>
        </motion.div>

        <motion.div initial="initial" animate="animate" variants={fadeUp} transition={{ delay: 0.1 }}>
          <Card>
            <p className="font-display text-sm font-semibold">{t('my_air.precautions_title')}</p>
            <p className="text-text-2 mt-2 text-sm">{t('my_air.cigarette_equivalent', { count: cig })}</p>
            <a className="text-accent mt-2 inline-block text-sm underline" href="https://cpcb.nic.in/national-air-quality-index/" target="_blank" rel="noreferrer">
              {t('my_air.precautions_link')}
            </a>
          </Card>
        </motion.div>

        <motion.div initial="initial" animate="animate" variants={fadeUp} transition={{ delay: 0.15 }}>
          <Card>
            <p className="font-display text-sm font-semibold">{t('my_air.hotspots_nearby')}</p>
            {hotspots.isPending ? (
              <LoadingSkeleton rows={1} className="mt-2" />
            ) : hotspots.isError ? (
              <ErrorState error={hotspots.error} onRetry={() => hotspots.refetch()} compact />
            ) : hotspots.data?.length ? (
              <ul className="mt-2 flex flex-col gap-2 text-sm">
                {hotspots.data.map((h) => (
                  <li key={h.id} className="flex items-center justify-between gap-2">
                    <span>
                      {t(`severity.${h.severity}`)} · <span className="tabular font-mono">{h.peak_pm25}</span> µg/m³
                    </span>
                    <OriginBadge origin={h.provenance.origin} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-text-2 mt-2 text-sm">{t('my_air.no_hotspots')}</p>
            )}
          </Card>
        </motion.div>

        <Button size="lg" data-testid="turn-on-alerts" onClick={turnOnAlerts}>
          {t('my_air.turn_on_alerts')}
        </Button>
        {pushNote && (
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="text-text-2 text-center text-sm" role="status">
            {pushNote}
          </motion.p>
        )}
      </main>
    </PageTransition>
  );
}
