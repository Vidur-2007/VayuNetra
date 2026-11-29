// Lenis smooth scroll — landing only (master §12.7). Disabled under reduced motion, since smoothing the
// scroll is itself a motion effect. In-page anchors (#street, #cta…) glide through Lenis too.
import { useEffect } from 'react';
import Lenis from 'lenis';

let active: Lenis | null = null;

/** Scroll to a y offset or a selector, smoothly when Lenis is running, instantly otherwise. */
export function scrollToTarget(target: number | string) {
  if (active) return active.scrollTo(target, { duration: 1.2 });
  if (typeof target === 'number') window.scrollTo({ top: target });
  else document.querySelector(target)?.scrollIntoView();
}

export function useLenisScroll(reducedMotion: boolean) {
  useEffect(() => {
    if (reducedMotion) return;
    const lenis = new Lenis({ lerp: 0.09, smoothWheel: true, anchors: true });
    active = lenis;
    let raf = 0;
    function loop(time: number) {
      lenis.raf(time);
      raf = requestAnimationFrame(loop);
    }
    raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      lenis.destroy();
      if (active === lenis) active = null;
    };
  }, [reducedMotion]);
}
