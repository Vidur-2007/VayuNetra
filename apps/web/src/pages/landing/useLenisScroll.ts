// Lenis smooth scroll — landing only (master §12.7). Disabled under reduced motion, since smoothing the
// scroll is itself a motion effect.
import { useEffect } from 'react';
import Lenis from 'lenis';

export function useLenisScroll(reducedMotion: boolean) {
  useEffect(() => {
    if (reducedMotion) return;
    const lenis = new Lenis({ duration: 1.1, smoothWheel: true });
    let raf = 0;
    function loop(time: number) {
      lenis.raf(time);
      raf = requestAnimationFrame(loop);
    }
    raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      lenis.destroy();
    };
  }, [reducedMotion]);
}
