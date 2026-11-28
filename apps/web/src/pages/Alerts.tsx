// Alerts & Routes (D3, master §12.8): alerts list, school-commute setup, festival alerts, WhatsApp share.
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { PageTransition } from '@/design/components/PageTransition';
import { EmptyState, ErrorState, LoadingSkeleton } from '@/design/components/StateViews';
import { Button } from '@/design/ui/button';
import { Card, CardDescription, CardTitle } from '@/design/ui/card';
import { api, qk } from '@/lib/api/endpoints';
import { usePrefs } from '@/lib/prefs/store';
import type { Lang } from '@/contract/types';

function shareWhatsApp(text: string) {
  window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener');
}

export default function Alerts() {
  const { t, i18n } = useTranslation();
  const prefs = usePrefs();
  const alerts = useQuery({ queryKey: qk.alerts({ ward_id: prefs.ward_id ?? undefined }), queryFn: () => api.alerts({ ward_id: prefs.ward_id ?? undefined }) });
  const lang = (i18n.language as Lang) || 'en';

  return (
    <PageTransition>
      <main className="mx-auto flex max-w-2xl flex-col gap-6 px-6 py-8">
        <h1 className="font-display text-lg font-semibold">{t('alerts.title')}</h1>

        {alerts.isPending && <LoadingSkeleton rows={3} />}
        {alerts.isError && <ErrorState error={alerts.error} onRetry={() => alerts.refetch()} />}
        {alerts.data && alerts.data.length === 0 && <EmptyState />}
        {alerts.data && alerts.data.length > 0 && (
          <div className="flex flex-col gap-3">
            {alerts.data.map((a) => (
              <Card key={a.id} data-testid="alert-card">
                <CardTitle className="capitalize">{a.kind}</CardTitle>
                <CardDescription lang={lang}>{a.message[lang] ?? a.message.en}</CardDescription>
                <Button variant="outline" size="sm" className="mt-2 self-start" onClick={() => shareWhatsApp(a.message[lang] ?? a.message.en)}>
                  {t('alerts.share_whatsapp')}
                </Button>
              </Card>
            ))}
          </div>
        )}

        <Card>
          <CardTitle>{t('alerts.school_commute_title')}</CardTitle>
          <CardDescription>{t('alerts.school_commute_setup')}</CardDescription>
        </Card>
      </main>
    </PageTransition>
  );
}
