// i18next bootstrap — en/hi/te (master §12/§4.2). Namespace: common (D0.2).
import i18n, { type BackendModule } from 'i18next';
import { initReactI18next } from 'react-i18next';
import type { Lang } from '@/contract/types';
import { usePrefs } from '@/lib/prefs/store';

export const LANGS: Lang[] = ['en', 'hi', 'te'];

export const LANGUAGE_NAMES: Record<Lang, string> = {
  en: 'English',
  hi: 'हिन्दी',
  te: 'తెలుగు',
};

export const SPEECH_CODES: Record<Lang, string> = {
  en: 'en-IN',
  hi: 'hi-IN',
  te: 'te-IN',
};

const bundles = import.meta.glob<{ default: Record<string, unknown> }>('./locales/*/common.json');

const backend: BackendModule = {
  type: 'backend',
  init() {},
  read(language, namespace, callback) {
    const load = bundles[`./locales/${language}/${namespace}.json`];
    if (!load) return callback(null, {});
    load()
      .then((m) => callback(null, m.default))
      .catch((e: Error) => callback(e, null));
  },
};

function applyDocumentLang(lng: string) {
  document.documentElement.lang = lng;
}

let ready: Promise<unknown> | null = null;

export function initI18n() {
  if (ready) return ready;
  const lng = usePrefs.getState().lang;
  i18n.on('languageChanged', applyDocumentLang);
  ready = i18n
    .use(backend)
    .use(initReactI18next)
    .init({
      lng,
      fallbackLng: 'en',
      supportedLngs: LANGS,
      ns: ['common'],
      defaultNS: 'common',
      interpolation: { escapeValue: false },
      react: { useSuspense: true },
      returnNull: false,
    });
  applyDocumentLang(lng);
  return ready;
}

export async function setLanguage(lang: Lang) {
  usePrefs.getState().set({ lang });
  await i18n.changeLanguage(lang);
}

export { i18n };
