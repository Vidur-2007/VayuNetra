// Ward report card (D9, stretch — master §12.8). Phase 0: route + placeholder; built out in D-P2.
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { PageTransition } from '@/design/components/PageTransition';
import { Card, CardTitle } from '@/design/ui/card';
import { WARD_BY_ID } from '@/mocks/data/wards';

export default function WardCard() {
  const { t } = useTranslation();
  const { id } = useParams();
  const ward = id ? WARD_BY_ID.get(id) : undefined;

  return (
    <PageTransition>
      <main className="mx-auto flex max-w-2xl flex-col gap-4 px-6 py-8">
        <h1 className="font-display text-[28px] leading-[34px] font-semibold">{t('ward_card.title')}</h1>
        <Card>
          <CardTitle as="h2">{ward?.name ?? id}</CardTitle>
          <p className="text-text-2 mt-2 text-sm">{t('ward_card.weekly_grade')}: —</p>
          <p className="text-text-2 text-sm">{t('ward_card.top_source')}: —</p>
        </Card>
      </main>
    </PageTransition>
  );
}
