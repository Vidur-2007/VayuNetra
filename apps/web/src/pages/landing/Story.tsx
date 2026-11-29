// "One reading, start to finish": a pinned scene that changes with scroll — Monitor, Trace, Forecast, Act, Verify.
// Chips carry the live numbers the page already loaded; the scene eases between five illustrated states.
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AnimatePresence, motion, useMotionValueEvent, useScroll } from 'motion/react';
import { baseScene, pixelReveal, useScene, type SceneState } from './scene';
import { scrollToTarget } from './useLenisScroll';
import { Scramble } from './Scramble';

const STATES: Partial<SceneState>[] = [
  { haze: 0.55, sensors: 1, plume: 0.6, traj: 0, calm: 0, sensorColor: '#F29C33' },
  { haze: 0.55, sensors: 0.4, plume: 1, traj: 1, calm: 0, sensorColor: '#F29C33' },
  { haze: 0.85, sensors: 0.4, plume: 0.9, traj: 0, calm: 0, hazeColor: '170,140,120', sensorColor: '#E93F33' },
  { haze: 0.4, sensors: 0.4, plume: 0.25, traj: 0, calm: 1, sensorColor: '#E2D02B' },
  { haze: 0.12, sensors: 1, plume: 0.15, traj: 0, calm: 0.6, sensorColor: '#55A84F' },
];
const KEYS = ['monitor', 'trace', 'forecast', 'act', 'verify'] as const;

export function Story({ chips, reduced }: { chips: string[]; reduced: boolean }) {
  const { t } = useTranslation();
  const section = useRef<HTMLElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const wipe = useRef<HTMLCanvasElement>(null);
  const fill = useRef<HTMLDivElement>(null);
  const target = useRef<SceneState>(baseScene(STATES[0]));
  useScene(canvas, target, false);
  const [step, setStep] = useState(0);
  const { scrollYProgress } = useScroll({ target: section, offset: ['start start', 'end end'] });

  useMotionValueEvent(scrollYProgress, 'change', (v) => {
    if (fill.current) fill.current.style.transform = `scaleX(${v})`;
    setStep(Math.min(KEYS.length - 1, Math.floor(v * KEYS.length)));
  });

  const first = useRef(true);
  useEffect(() => {
    target.current = baseScene({ ...STATES[step], restart: step });
    if (first.current) {
      first.current = false;
      return;
    }
    if (!reduced && wipe.current) pixelReveal(wipe.current, '#F5F3EE', 18);
  }, [step, reduced]);

  const go = (i: number) => {
    const el = section.current;
    if (!el) return;
    const top = el.getBoundingClientRect().top + window.scrollY;
    const span = el.offsetHeight - window.innerHeight;
    scrollToTarget(top + ((i + 0.5) / KEYS.length) * span);
  };

  const key = KEYS[step];
  return (
    <section ref={section} id="story" className="vnl-story" aria-label={t('landing.story.title')}>
      <div className="vnl-story-pin">
        <div className="vnl-story-head">
          <h2>
            <Scramble text={t('landing.story.title')} />
          </h2>
        </div>
        <div className="vnl-frame vnl-story-frame">
          <canvas ref={canvas} className="vnl-fill" aria-hidden />
          <div className="vnl-story-scrim" />
          <canvas ref={wipe} className="vnl-fill vnl-wipe" aria-hidden />
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={key}
              className="vnl-story-copy"
              initial={{ opacity: 0, y: 24 }}
              animate={{ opacity: 1, y: 0, transition: { duration: 0.5, ease: [0.16, 1, 0.3, 1] } }}
              exit={{ opacity: 0, y: -18, transition: { duration: 0.2 } }}
            >
              {chips[step] && <div className="vnl-story-chip">{chips[step]}</div>}
              <p className="vnl-story-desc">{t(`landing.story.${key}.d`)}</p>
              <div className="vnl-story-word" aria-live="polite">
                {t(`landing.story.${key}.k`)}
              </div>
            </motion.div>
          </AnimatePresence>
        </div>
        <div className="vnl-story-bar">
          <div className="vnl-track">
            <div ref={fill} className="vnl-track-fill" />
          </div>
          <div className="vnl-steps" role="group" aria-label={t('landing.story.steps_label')}>
            {KEYS.map((k, i) => (
              <button key={k} type="button" className="vnl-step" aria-current={i === step ? 'step' : undefined} onClick={() => go(i)}>
                {t(`landing.story.${k}.k`)}
              </button>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
