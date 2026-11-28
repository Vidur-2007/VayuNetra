// i18next — English first; Hindi and Telugu authority strings come in C12.
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from '@/i18n/en/common.json';

void i18n.use(initReactI18next).init({
  resources: { en: { common: en } },
  lng: 'en',
  fallbackLng: 'en',
  defaultNS: 'common',
  interpolation: { escapeValue: false },
  returnNull: false,
});

i18n.on('languageChanged', (lng) => document.documentElement.setAttribute('lang', lng));

export { i18n };
