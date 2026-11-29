// Alerts & Routes (D3, master §12.8): alerts list, school-commute setup, festival alerts, WhatsApp share.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { PageTransition } from '@/design/components/PageTransition';
import { EmptyState, ErrorState, LoadingSkeleton } from '@/design/components/StateViews';
import { Button } from '@/design/ui/button';
import { Card, CardDescription, CardTitle } from '@/design/ui/card';
import { api, qk } from '@/lib/api/endpoints';
import { usePrefs } from '@/lib/prefs/store';
import { readSchoolCommuteConfig, writeSchoolCommuteConfig, WARD_NAMES } from '@/mocks/data/alerts';
import { fadeUp } from '@/design/motion';
import type { Lang } from '@/contract/types';

function shareWhatsApp(text: string) {
  window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener');
}

function SchoolCommuteForm() {
  const { t } = useTranslation();
  const existing = readSchoolCommuteConfig();
  const [wardId, setWardId] = useState(existing?.ward_id ?? WARD_NAMES[0].id);
  const [time, setTime] = useState(existing?.time ?? '07:30');
  const [saved, setSaved] = useState(false);

  function save() {
    const place = WARD_NAMES.find((w) => w.id === wardId);
    writeSchoolCommuteConfig({ ward_id: wardId, place_name: place?.name ?? wardId, time });
    setSaved(true);
  }

  return (
    <Card>
      <CardTitle as="h2">{t('alerts.school_commute_title')}</CardTitle>
      <CardDescription>{t('alerts.school_commute_setup')}</CardDescription>
      <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-end">
        <label className="flex flex-1 flex-col gap-1 text-sm">
          <span className="text-text-2">{t('alerts.school_commute_place')}</span>
          <select
            value={wardId}
            onChange={(e) => {
              setWardId(e.target.value);
              setSaved(false);
            }}
            className="border-line touch-target rounded-[6px] border bg-transparent px-3 py-2 text-sm"
          >
            {WARD_NAMES.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-text-2">{t('alerts.school_commute_time')}</span>
          <input
            type="time"
            value={time}
            onChange={(e) => {
              setTime(e.target.value);
              setSaved(false);
            }}
            className="border-line touch-target rounded-[6px] border bg-transparent px-3 py-2 text-sm"
          />
        </label>
        <Button onClick={save} data-testid="save-school-commute">
          {t('alerts.school_commute_save')}
        </Button>
      </div>
      {saved && (
        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="text-success mt-2 text-sm" role="status">
          {t('alerts.school_commute_saved')}
        </motion.p>
      )}
    </Card>
  );
}

export default function Alerts() {
  const { t, i18n } = useTranslation();
  const prefs = usePrefs();
  const alerts = useQuery({ queryKey: qk.alerts({ ward_id: prefs.ward_id ?? undefined }), queryFn: () => api.alerts({ ward_id: prefs.ward_id ?? undefined }) });
  const lang = (i18n.language as Lang) || 'en';

  return (
    <PageTransition>
      <main className="mx-auto flex max-w-2xl flex-col gap-6 px-6 py-8">
        <h1 className="font-display text-[28px] leading-[34px] font-semibold">{t('alerts.title')}</h1>

        {alerts.isPending && <LoadingSkeleton rows={3} />}
        {alerts.isError && <ErrorState error={alerts.error} onRetry={() => alerts.refetch()} />}
        {alerts.data && alerts.data.length === 0 && <EmptyState />}
        {alerts.data && alerts.data.length > 0 && (
          <div className="flex flex-col gap-3">
            {alerts.data.map((a, i) => (
              <motion.div key={a.id} initial="initial" animate="animate" variants={fadeUp} transition={{ delay: i * 0.05 }}>
                <Card data-testid="alert-card">
                  <CardTitle as="h2">{t(`alert_kind.${a.kind}`)}</CardTitle>
                  <CardDescription lang={lang}>{a.message[lang] ?? a.message.en}</CardDescription>
                  <Button variant="outline" size="sm" className="mt-2 self-start" onClick={() => shareWhatsApp(a.message[lang] ?? a.message.en)}>
                    {t('alerts.share_whatsapp')}
                  </Button>
                </Card>
              </motion.div>
            ))}
          </div>
        )}

        <SchoolCommuteForm />
      </main>
    </PageTransition>
  );
}
