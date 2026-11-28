// Onboarding (D1, Duolingo-style — master §12.2/§12.3): one question per step, one primary action.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { PageTransition } from '@/design/components/PageTransition';
import { Button } from '@/design/ui/button';
import { usePrefs } from '@/lib/prefs/store';
import { setLanguage } from '@/lib/i18n';
import { LANGS, LANGUAGE_NAMES } from '@/lib/i18n';
import { WARD_NAMES } from '@/mocks/data/alerts';
import type { Lang } from '@/contract/types';
import { cn } from '@/lib/utils';

type Step = 'location' | 'language' | 'alerts';
const STEPS: Step[] = ['location', 'language', 'alerts'];

export default function Welcome() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const prefs = usePrefs();
  const [stepIdx, setStepIdx] = useState(0);
  const step = STEPS[stepIdx];

  const next = () => {
    if (stepIdx < STEPS.length - 1) setStepIdx(stepIdx + 1);
    else {
      prefs.set({ onboarded: true });
      navigate('/app');
    }
  };

  return (
    <PageTransition>
      <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-8 px-6 py-10">
        <div className="flex gap-1.5" role="progressbar" aria-valuenow={stepIdx + 1} aria-valuemin={1} aria-valuemax={STEPS.length}>
          {STEPS.map((s, i) => (
            <span key={s} className={cn('h-1.5 flex-1 rounded-full', i <= stepIdx ? 'bg-accent' : 'bg-surface-2')} />
          ))}
        </div>

        {step === 'location' && (
          <div className="flex flex-1 flex-col gap-4">
            <h1 className="font-display text-2xl font-semibold">{t('onboarding.location_title')}</h1>
            <p className="text-text-2 text-sm">{t('onboarding.location_choose_ward')}</p>
            <div className="grid grid-cols-2 gap-3">
              {WARD_NAMES.map((w) => (
                <button
                  key={w.id}
                  type="button"
                  onClick={() => prefs.set({ ward_id: w.id })}
                  className={cn(
                    'touch-target rounded-[10px] border px-4 py-3 text-left text-sm font-medium transition-colors',
                    prefs.ward_id === w.id ? 'border-accent bg-accent/10' : 'border-line bg-surface',
                  )}
                  aria-pressed={prefs.ward_id === w.id}
                >
                  {w.name}
                </button>
              ))}
            </div>
          </div>
        )}

        {step === 'language' && (
          <div className="flex flex-1 flex-col gap-4">
            <h1 className="font-display text-2xl font-semibold">{t('onboarding.language_title')}</h1>
            <div className="flex flex-col gap-3">
              {LANGS.map((lang: Lang) => (
                <button
                  key={lang}
                  type="button"
                  lang={lang}
                  onClick={() => setLanguage(lang)}
                  className={cn(
                    'touch-target rounded-[10px] border px-4 py-3 text-left text-base font-medium transition-colors',
                    prefs.lang === lang ? 'border-accent bg-accent/10' : 'border-line bg-surface',
                  )}
                  aria-pressed={prefs.lang === lang}
                >
                  {LANGUAGE_NAMES[lang]}
                </button>
              ))}
            </div>
          </div>
        )}

        {step === 'alerts' && (
          <div className="flex flex-1 flex-col gap-4">
            <h1 className="font-display text-2xl font-semibold">{t('onboarding.alerts_title')}</h1>
            <p className="text-text-2 text-sm">{t('onboarding.alerts_desc')}</p>
            <div className="flex flex-col gap-3">
              <button
                type="button"
                onClick={() => prefs.set({ alerts_opt_in: true })}
                className={cn('touch-target rounded-[10px] border px-4 py-3 text-left text-base font-medium', prefs.alerts_opt_in ? 'border-accent bg-accent/10' : 'border-line bg-surface')}
                aria-pressed={prefs.alerts_opt_in}
              >
                {t('onboarding.alerts_yes')}
              </button>
              <button
                type="button"
                onClick={() => prefs.set({ alerts_opt_in: false })}
                className={cn('touch-target rounded-[10px] border px-4 py-3 text-left text-base font-medium', !prefs.alerts_opt_in ? 'border-accent bg-accent/10' : 'border-line bg-surface')}
                aria-pressed={!prefs.alerts_opt_in}
              >
                {t('onboarding.alerts_no')}
              </button>
            </div>
          </div>
        )}

        <Button size="lg" onClick={next} data-testid="onboarding-continue">
          {t('onboarding.continue')}
        </Button>
      </main>
    </PageTransition>
  );
}
