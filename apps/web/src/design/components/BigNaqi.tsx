// My Air's bright moment (master §12.8): the big NAQI number in band colour + band name.
import { useTranslation } from 'react-i18next';
import type { Naqi } from '@/contract/types';
import { BAND_TEXT_ON_LIGHT, POLLUTANT_LABEL } from '@/lib/naqi/band';
import { ProvenanceLine } from './ProvenanceLine';

export function BigNaqi({ naqi }: { naqi: Naqi }) {
  const { t } = useTranslation();
  const textColor = BAND_TEXT_ON_LIGHT[naqi.band];
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-baseline gap-3">
        <span className="font-mono tabular text-[56px] leading-none font-medium sm:text-[64px]" style={{ color: textColor }}>
          {naqi.value}
        </span>
        <span className="font-display text-xl font-semibold">{t(`naqi_band.${naqi.band}`)}</span>
      </div>
      <p className="text-text-2 text-sm">
        {t('my_air.dominant_pollutant')}: {POLLUTANT_LABEL[naqi.dominant]}
      </p>
      <ProvenanceLine provenance={naqi.provenance} />
    </div>
  );
}
