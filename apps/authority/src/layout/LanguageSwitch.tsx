// Language switch (C12): English, हिंदी, తెలుగు for the key authority strings.
import { useTranslation } from 'react-i18next';
import { LANGS } from '@/lib/i18n';
import { cn } from '@/lib/utils';

export function LanguageSwitch() {
  const { t, i18n } = useTranslation();
  return (
    <div role="radiogroup" aria-label={t('shell.language')} className="bg-bg flex rounded-[10px] p-0.5" data-testid="language-switch">
      {LANGS.map((l) => (
        <button
          key={l.id}
          type="button"
          role="radio"
          lang={l.id}
          aria-checked={i18n.language === l.id}
          aria-label={l.name}
          onClick={() => void i18n.changeLanguage(l.id)}
          className={cn('min-h-11 flex-1 rounded-[5px] text-[13px] transition-colors md:min-h-9', i18n.language === l.id ? 'bg-surface-2 text-text font-medium' : 'text-text-2 hover:text-text')}
          data-testid={`lang-${l.id}`}
        >
          {l.short}
        </button>
      ))}
    </div>
  );
}
