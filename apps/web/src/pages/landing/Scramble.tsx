// Heading that unscrambles letter by letter the first time it scrolls into view (Latin text only:
// Devanagari and Telugu clusters would break apart, so those languages just fade in).
import { useEffect, useRef, useState } from 'react';
import { useInView, useReducedMotion } from 'motion/react';

const LETTERS = 'abcdefghijklmnopqrstuvwxyz';

export function Scramble({ text }: { text: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.6 });
  const reduced = useReducedMotion();
  const [frameText, setFrameText] = useState<string | null>(null);
  useEffect(() => {
    if (!inView || reduced || !/^[\x20-\x7E’]+$/.test(text)) return;
    let frame = 0;
    const total = 26;
    let raf = 0;
    const tick = () => {
      setFrameText(
        text
          .split('')
          .map((ch, i) => (ch === ' ' || frame / total > i / text.length + 0.15 ? ch : Math.random() < 0.5 ? ' ' : LETTERS[(Math.random() * 26) | 0]))
          .join(''),
      );
      if (++frame <= total) raf = requestAnimationFrame(tick);
      else setFrameText(null);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [inView, reduced, text]);
  return (
    <span ref={ref}>
      <span className="sr-only">{text}</span>
      <span aria-hidden>{frameText ?? text}</span>
    </span>
  );
}
