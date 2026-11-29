// Data-origin badge glyphs — master §12.5. Text + glyph, never colour alone.
import type { Origin } from '@/contract/types';

export const ORIGIN_GLYPH: Record<Origin, string> = {
  observed: '●',
  modelled: '◐',
  forecast: '◔',
  interpolated: '◌',
  simulated: '◇',
  replay: '⟲',
};

export const ORIGIN_LABEL: Record<Origin, string> = {
  observed: 'Observed',
  modelled: 'Modelled',
  forecast: 'Forecast',
  interpolated: 'Interpolated',
  simulated: 'Simulated',
  replay: 'Replay',
};
