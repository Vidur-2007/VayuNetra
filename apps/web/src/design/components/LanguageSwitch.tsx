// en/hi/te switch (master §12.2 Duolingo-style onboarding tiles reused here as a compact control).
import { useTranslation } from 'react-i18next';
import type { Lang } from '@/contract/types';
import { LANGS, LANGUAGE_NAMES, setLanguage } from '@/lib/i18n';
import { cn } from '@/lib/utils';

export function LanguageSwitch({ className }: { className?: string }) {
  const { i18n } = useTranslation();
  const current = (i18n.language as Lang) || 'en';
  return (
    <div className={cn('inline-flex items-center gap-1 rounded-[10px] bg-surface-2 p-1', className)} role="radiogroup" aria-label="Language">
      {LANGS.map((lang) => (
        <button
          key={lang}
          type="button"
          role="radio"
          aria-checked={current === lang}
          onClick={() => setLanguage(lang)}
          lang={lang}
          className={cn(
            'touch-target rounded-[6px] px-3 py-1.5 text-sm font-medium transition-colors',
            current === lang ? 'bg-surface text-text' : 'text-text-2 hover:text-text',
          )}
        >
          {LANGUAGE_NAMES[lang]}
        </button>
      ))}
    </div>
  );
}
