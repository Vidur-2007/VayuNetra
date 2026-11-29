// Demo sign-in (no real auth): one primary button.
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router';
import { Button } from '@/components/ui/button';
import { Logo } from '@/layout/Logo';
import { useAuth } from '@/lib/auth';

export default function SignIn() {
  const { t } = useTranslation();
  const signIn = useAuth((s) => s.signIn);
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/';
  return (
    <main className="bg-contours grid min-h-dvh place-items-center p-6">
      <div className="bg-surface w-full max-w-md rounded-[18px] p-8">
        <Logo />
        <h1 className="font-display mt-8 text-[28px] leading-[34px] font-semibold">{t('signin.title')}</h1>
        <p className="text-text-2 mt-2">{t('signin.body')}</p>
        <Button
          variant="primary"
          size="lg"
          className="mt-8 w-full"
          data-testid="enter-authority"
          onClick={() => {
            signIn();
            navigate(from === '/sign-in' ? '/' : from, { replace: true });
          }}
        >
          {t('signin.enter')}
        </Button>
        <p className="text-text-2 mt-4 text-[13px] leading-5">{t('signin.note')}</p>
      </div>
    </main>
  );
}
