// Voice input — Web Speech API, en-IN/hi-IN/te-IN (D6 "optional text or voice", D7 Ask's voice button).
import { useCallback, useRef, useState } from 'react';
import type { Lang } from '@/contract/types';
import { SPEECH_CODES } from '@/lib/i18n';

export function useSpeechRecognition(lang: Lang) {
  const [listening, setListening] = useState(false);
  const [supported] = useState(() => typeof window !== 'undefined' && !!(window.SpeechRecognition || window.webkitSpeechRecognition));
  const recRef = useRef<SpeechRecognitionLike | null>(null);

  const start = useCallback(
    (onResult: (text: string) => void) => {
      const Ctor = typeof window === 'undefined' ? undefined : (window.SpeechRecognition ?? window.webkitSpeechRecognition);
      if (!Ctor) return;
      const rec = new Ctor();
      rec.lang = SPEECH_CODES[lang];
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = (e) => {
        const text = e.results[0]?.[0]?.transcript ?? '';
        if (text) onResult(text);
      };
      rec.onerror = () => setListening(false);
      rec.onend = () => setListening(false);
      recRef.current = rec;
      setListening(true);
      rec.start();
    },
    [lang],
  );

  const stop = useCallback(() => {
    recRef.current?.stop();
    setListening(false);
  }, []);

  return { listening, supported, start, stop };
}
