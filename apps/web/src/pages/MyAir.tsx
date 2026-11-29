// My Air (D2, master §12.8): big NAQI, forecast strip, best time outside, precautions, cigarette-equivalent,
// nearby hotspots, "Turn on alerts". One primary action: Turn on alerts.
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { PageTransition } from '@/design/components/PageTransition';
import { BigNaqi } from '@/design/components/BigNaqi';
import { ForecastStrip } from '@/design/components/ForecastStrip';
import { OriginBadge } from '@/design/components/OriginBadge';
import { ErrorState, LoadingSkeleton } from '@/design/components/StateViews';
import { Button } from '@/design/ui/button';
import { Card } from '@/design/ui/card';
import { api, qk } from '@/lib/api/endpoints';
import { usePrefs } from '@/lib/prefs/store';
import { cigaretteEquivalent } from '@/lib/naqi/band';
import { WARDS } from '@/mocks/data/wards';
import { fadeUp } from '@/design/motion';

export default function MyAir() {
  const { t } = useTranslation();
  const prefs = usePrefs();
  const wardId = prefs.ward_id ?? WARDS[0].id;

  const airNow = useQuery({ queryKey: qk.airNow({ ward_id: wardId }), queryFn: () => api.airNow({ ward_id: wardId }) });
  const forecast = useQuery({ queryKey: qk.forecast({ kind: 'ward', id: wardId }), queryFn: () => api.forecast({ kind: 'ward', id: wardId }) });
  const hotspots = useQuery({ queryKey: qk.hotspots, queryFn: () => api.hotspots() });

  if (airNow.isPending) {
    return (
      <PageTransition>
        <main className="mx-auto max-w-2xl px-6 py-8">
          <LoadingSkeleton rows={4} />
        </main>
      </PageTransition>
    );
  }
  if (airNow.isError || !airNow.data) {
    return (
      <PageTransition>
        <main className="mx-auto max-w-2xl px-6 py-8">
          <ErrorState error={airNow.error} onRetry={() => airNow.refetch()} />
        </main>
      </PageTransition>
    );
  }

  const naqi = airNow.data.naqi;
  const cig = airNow.data.cigarettes_equiv ?? cigaretteEquivalent(naqi.value);

  return (
    <PageTransition>
      <main className="mx-auto flex max-w-2xl flex-col gap-6 px-6 py-8">
        <h1 className="font-display text-lg font-semibold">{t('my_air.title')}</h1>

        <motion.div initial="initial" animate="animate" variants={fadeUp}>
          <Card>
            <BigNaqi naqi={naqi} />
          </Card>
        </motion.div>

        <motion.div initial="initial" animate="animate" variants={fadeUp} transition={{ delay: 0.05 }}>
          <Card>
            {forecast.isPending && <LoadingSkeleton rows={2} />}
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

        <Button size="lg" data-testid="turn-on-alerts" onClick={() => prefs.set({ alerts_opt_in: true })}>
          {t('my_air.turn_on_alerts')}
        </Button>
      </main>
    </PageTransition>
  );
}
