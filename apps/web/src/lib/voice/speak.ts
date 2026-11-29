// Read aloud — speechSynthesis (D7: the assistant's answer, read aloud in the asked language).
import type { Lang } from '@/contract/types';
import { SPEECH_CODES } from '@/lib/i18n';

export function speak(text: string, lang: Lang) {
  if (typeof window === 'undefined' || !window.speechSynthesis) return false;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = SPEECH_CODES[lang];
  window.speechSynthesis.speak(utter);
  return true;
}

export function stopSpeaking() {
  if (typeof window !== 'undefined' && window.speechSynthesis) window.speechSynthesis.cancel();
}

export const speechSynthesisSupported = typeof window !== 'undefined' && !!window.speechSynthesis;
