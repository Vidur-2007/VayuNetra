// Ctrl/⌘K command palette (C0.6, Airbnb-style search): pages, wards, incidents.
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { MapPin, Siren } from 'lucide-react';
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from '@/components/ui/command';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog';
import { useIncidents, useWardName, useWards } from '@/lib/api/hooks';
import { POLLUTANT_LABEL } from '@/lib/naqi';
import { humanize } from '@/lib/format';
import { NAV } from './nav';

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const wards = useWards();
  const incidents = useIncidents();
  const wardName = useWardName();
  const go = (to: string) => {
    onOpenChange(false);
    navigate(to);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent showClose={false} className="top-[16%] max-w-xl translate-y-0 gap-0 overflow-hidden p-0">
        <DialogTitle className="sr-only">{t('palette.title')}</DialogTitle>
        <DialogDescription className="sr-only">{t('palette.description')}</DialogDescription>
        <Command loop>
          <CommandInput placeholder={t('palette.placeholder')} data-testid="palette-input" />
          <CommandList>
            <CommandEmpty>{t('palette.empty')}</CommandEmpty>
            <CommandGroup heading={t('palette.pages')}>
              {NAV.map((n) => (
                <CommandItem key={n.to} value={`page ${t(n.labelKey)}`} onSelect={() => go(n.to)}>
                  <n.icon aria-hidden />
                  {t(n.labelKey)}
                </CommandItem>
              ))}
            </CommandGroup>
            {(incidents.data?.length ?? 0) > 0 && (
              <CommandGroup heading={t('palette.incidents')}>
                {incidents.data!.map((i) => (
                  <CommandItem key={i.id} value={`incident ${i.id} ${i.summary ?? ''} ${wardName(i.ward_id)}`} onSelect={() => go(`/incident/${i.id}`)}>
                    <Siren aria-hidden />
                    <span className="truncate">
                      {POLLUTANT_LABEL[i.pollutant]} {i.kind} · {wardName(i.ward_id)}
                    </span>
                    <span className="text-text-2 ml-auto shrink-0 text-[12px]">{humanize(i.status)}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
            {wards.data && (
              <CommandGroup heading={t('palette.wards')}>
                {wards.data.features.map((f) => (
                  <CommandItem key={f.properties.id} value={`ward ${f.properties.name} ${f.properties.id}`} onSelect={() => go(`/?ward=${encodeURIComponent(f.properties.id)}`)}>
                    <MapPin aria-hidden />
                    {f.properties.name}
                    <span className="tabular text-text-2 ml-auto text-[12px]">{f.properties.id}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
          </CommandList>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
