// Hybrid mode: a small "mock data" badge appears whenever a call falls back to mocks (master §8.3).
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { onFallback } from './client';

export function MockFallbackBadge() {
  const { t } = useTranslation();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const unsub = onFallback(() => {
      setVisible(true);
      clearTimeout(timer);
      timer = setTimeout(() => setVisible(false), 4000);
    });
    return () => {
      unsub();
      clearTimeout(timer);
    };
  }, []);

  if (!visible) return null;
  return (
    <div className="bg-surface text-text-2 border-line pointer-events-none fixed bottom-4 left-1/2 z-50 -translate-x-1/2 rounded-[6px] border px-3 py-1.5 text-xs shadow-sm">
      {t('common.mock_data_badge')}
    </div>
  );
}
