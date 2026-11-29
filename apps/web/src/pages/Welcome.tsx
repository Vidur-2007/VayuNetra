// Onboarding (D1, Duolingo-style — master §12.2/§12.3): one question per step, one primary action.
import { useState, type ComponentProps, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { AnimatePresence, motion } from 'motion/react';
import { PageTransition } from '@/design/components/PageTransition';
import { Button } from '@/design/ui/button';
import { usePrefs } from '@/lib/prefs/store';
import { setLanguage } from '@/lib/i18n';
import { LANGS, LANGUAGE_NAMES } from '@/lib/i18n';
import { WARD_NAMES } from '@/mocks/data/alerts';
import { fadeUp, pressable } from '@/design/motion';
import type { Lang } from '@/contract/types';
import { cn } from '@/lib/utils';

type Step = 'location' | 'language' | 'alerts';
const STEPS: Step[] = ['location', 'language', 'alerts'];

function Choice({
  selected,
  onClick,
  index,
  className,
  children,
  ...rest
}: {
  selected: boolean;
  onClick: () => void;
  index: number;
  className?: string;
  children: ReactNode;
} & Omit<ComponentProps<typeof motion.button>, 'onClick' | 'className' | 'children'>) {
  return (
    <motion.button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0, transition: { duration: 0.24, delay: index * 0.05 } }}
      {...pressable}
      className={cn(
        'touch-target rounded-[10px] border px-4 py-3 text-left text-base font-medium transition-colors',
        selected ? 'border-accent bg-accent/10' : 'border-line bg-surface hover:bg-surface-2',
        className,
      )}
      {...rest}
    >
      {children}
    </motion.button>
  );
}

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
            <span key={s} className={cn('h-1.5 flex-1 rounded-full transition-colors', i <= stepIdx ? 'bg-accent' : 'bg-surface-2')} />
          ))}
        </div>

        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={step} initial="initial" animate="animate" variants={fadeUp} className="flex flex-1 flex-col gap-4">
            {step === 'location' && (
              <>
                <h1 className="font-display text-2xl font-semibold">{t('onboarding.location_title')}</h1>
                <p className="text-text-2 text-sm">{t('onboarding.location_choose_ward')}</p>
                <div className="grid grid-cols-2 gap-3">
                  {WARD_NAMES.map((w, i) => (
                    <Choice key={w.id} index={i} selected={prefs.ward_id === w.id} onClick={() => prefs.set({ ward_id: w.id })}>
                      {w.name}
                    </Choice>
                  ))}
                </div>
              </>
            )}

            {step === 'language' && (
              <>
                <h1 className="font-display text-2xl font-semibold">{t('onboarding.language_title')}</h1>
                <div className="flex flex-col gap-3">
                  {LANGS.map((lang: Lang, i) => (
                    <Choice key={lang} index={i} selected={prefs.lang === lang} onClick={() => setLanguage(lang)} lang={lang}>
                      {LANGUAGE_NAMES[lang]}
                    </Choice>
                  ))}
                </div>
              </>
            )}

            {step === 'alerts' && (
              <>
                <h1 className="font-display text-2xl font-semibold">{t('onboarding.alerts_title')}</h1>
                <p className="text-text-2 text-sm">{t('onboarding.alerts_desc')}</p>
                <div className="flex flex-col gap-3">
                  <Choice index={0} selected={prefs.alerts_opt_in} onClick={() => prefs.set({ alerts_opt_in: true })}>
                    {t('onboarding.alerts_yes')}
                  </Choice>
                  <Choice index={1} selected={!prefs.alerts_opt_in} onClick={() => prefs.set({ alerts_opt_in: false })}>
                    {t('onboarding.alerts_no')}
                  </Choice>
                </div>
              </>
            )}
          </motion.div>
        </AnimatePresence>

        <Button size="lg" onClick={next} data-testid="onboarding-continue">
          {t('onboarding.continue')}
        </Button>
      </main>
    </PageTransition>
  );
}
