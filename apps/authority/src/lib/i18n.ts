// i18next — English, Hindi and Telugu for the key authority strings (C12). The choice persists, and <html lang>
// follows it so the Devanagari/Telugu faces and their size steps from §12.4 apply.
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from '@/i18n/en/common.json';
import hi from '@/i18n/hi/common.json';
import te from '@/i18n/te/common.json';

export const LANGS = [
  { id: 'en', short: 'EN', name: 'English' },
  { id: 'hi', short: 'हि', name: 'हिंदी' },
  { id: 'te', short: 'తె', name: 'తెలుగు' },
] as const;
export type UiLang = (typeof LANGS)[number]['id'];

const KEY = 'vn.authority.lang';
const saved = (() => {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
})();
const initial: UiLang = LANGS.some((l) => l.id === saved) ? (saved as UiLang) : 'en';

void i18n.use(initReactI18next).init({
  resources: { en: { common: en }, hi: { common: hi }, te: { common: te } },
  lng: initial,
  fallbackLng: 'en',
  defaultNS: 'common',
  interpolation: { escapeValue: false },
  returnNull: false,
});
document.documentElement.setAttribute('lang', initial);

i18n.on('languageChanged', (lng) => {
  document.documentElement.setAttribute('lang', lng);
  try {
    localStorage.setItem(KEY, lng);
  } catch {
    /* private mode: not persisted */
  }
});

export { i18n };
