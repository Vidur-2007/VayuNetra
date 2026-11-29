// Install prompt (D4). Global chrome, not a per-screen primary action, so it never competes with each
// screen's own one primary button (master §12.3 Hick's Law).
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { motion, AnimatePresence } from 'motion/react';
import { X } from 'lucide-react';
import { useInstallPrompt } from '@/lib/pwa/install';
import { Button } from '@/design/ui/button';

export function InstallBanner() {
  const { t } = useTranslation();
  const { canInstall, ios, promptInstall } = useInstallPrompt();
  const [dismissed, setDismissed] = useState(false);
  const show = (canInstall || ios) && !dismissed;

  return (
    <AnimatePresence>
      {show && (
        <motion.div
          initial={{ opacity: 0, y: -12 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -12 }}
          transition={{ duration: 0.24 }}
          className="bg-surface-2 flex items-center justify-between gap-3 px-4 py-2 text-sm"
          role="status"
        >
          <span>{ios ? t('install.ios_hint') : t('install.prompt')}</span>
          <div className="flex shrink-0 items-center gap-2">
            {!ios && (
              <Button size="sm" onClick={() => promptInstall().then(() => setDismissed(true))} data-testid="install-app">
                {t('install.action')}
              </Button>
            )}
            <button type="button" onClick={() => setDismissed(true)} className="text-text-2 touch-target px-2" aria-label={t('common.close')}>
              <X className="size-4" aria-hidden />
            </button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
