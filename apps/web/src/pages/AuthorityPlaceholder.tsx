// "Coming from the authority app" — until C's app is mounted at /authority/ after integration (master §4.2,
// citizen spec: "until then show a placeholder page inside D only").
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { PageTransition } from '@/design/components/PageTransition';
import { Button } from '@/design/ui/button';

export default function AuthorityPlaceholder() {
  const { t } = useTranslation();
  return (
    <PageTransition>
      <main className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center gap-4 px-6 text-center">
        <h1 className="font-display text-xl font-semibold">{t('authority_placeholder.title')}</h1>
        <p className="text-text-2 text-sm">{t('authority_placeholder.body')}</p>
        <Button asChild variant="outline">
          <Link to="/">{t('common.back')}</Link>
        </Button>
      </main>
    </PageTransition>
  );
}
