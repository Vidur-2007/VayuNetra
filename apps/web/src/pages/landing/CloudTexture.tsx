// Desaturated "cloudy sky" texture behind the hero 3D scene (master §12.6: textured backgrounds, never
// gradients). An SVG turbulence filter stands in for a licensed sky photograph.
export function CloudTexture() {
  return (
    <svg className="absolute inset-0 h-full w-full" aria-hidden preserveAspectRatio="none">
      <filter id="vn-cloud-noise">
        <feTurbulence type="fractalNoise" baseFrequency="0.012 0.02" numOctaves={3} seed={7} result="noise" />
        <feColorMatrix in="noise" type="matrix" values="0 0 0 0 0.75  0 0 0 0 0.76  0 0 0 0 0.8  0 0 0 0.5 0" />
      </filter>
      <rect width="100%" height="100%" filter="url(#vn-cloud-noise)" />
    </svg>
  );
}
