// Plain names for SourceCategory (§7.3). Honest wording (§2.4): these are probable sources, never "the cause".
import type { SourceCategory } from '@/contract/types';

export const SOURCE_LABEL: Record<SourceCategory, string> = {
  traffic: 'Traffic',
  construction_dust: 'Construction dust',
  industry: 'Industry',
  waste_burning: 'Waste burning',
  biomass_burning: 'Biomass burning',
  road_dust: 'Road dust',
  natural_dust: 'Natural dust',
  regional_transport: 'Regional transport',
  household: 'Household',
  other: 'Other sources',
};

export const STRENGTH: Record<'low' | 'medium' | 'high', { dots: string; word: string }> = {
  low: { dots: '●○○', word: 'Low' },
  medium: { dots: '●●○', word: 'Medium' },
  high: { dots: '●●●', word: 'High' },
};
