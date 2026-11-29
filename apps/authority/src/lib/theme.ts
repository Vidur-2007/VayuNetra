// Resolved theme colours for places that cannot use CSS variables (Leaflet SVG attributes, canvas layers,
// chart fills). Read from the active data-theme on <html>, so the map follows tokens.css.
export interface MapPalette {
  surface2: string;
  line: string;
  text: string;
  text2: string;
  accent: string;
}

export function themePalette(): MapPalette {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
  return {
    surface2: v('--surface-2', '#ebe5d9'),
    line: v('--line', '#dcd4c5'),
    text: v('--text', '#1e1d1a'),
    text2: v('--text-2', '#6b655b'),
    accent: v('--accent', '#2f6b4f'),
  };
}
