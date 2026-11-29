// Illustrated Hyderabad street scene for the landing (hero, story, inline statement chips, report CTA).
// Plain 2D canvas: skyline, Charminar silhouette, a stack with a plume, a street with traffic, rooftop sensors
// and a dashed source trajectory. Every knob is a 0..1 number so the story can ease between states.
import { useEffect, useRef } from 'react';

export interface SceneState {
  haze: number;
  hazeColor: string; // "r,g,b"
  sensors: number;
  plume: number;
  traj: number;
  calm: number;
  sensorColor: string;
  /** Bump to redraw the trajectory from the stack. */
  restart?: number;
}

export const baseScene = (over: Partial<SceneState> = {}): SceneState => ({
  haze: 0.55,
  hazeColor: '196,170,140',
  sensors: 0,
  plume: 0.6,
  traj: 0,
  calm: 0,
  sensorColor: '#F29C33',
  ...over,
});

export function seeded(seed: number) {
  let s = seed;
  return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

// Fixed geometry, generated once from a seeded RNG so every canvas draws the same city.
const rnd = seeded(7);
const HILLS = Array.from({ length: 60 }, (_, i) => ({ x: i / 59, h: 0.06 + rnd() * 0.05 }));
const SKYLINE: { x: number; w: number; h: number }[] = [];
for (let x = 0; x < 1.02; ) {
  const w = 0.012 + rnd() * 0.03;
  SKYLINE.push({ x, w, h: 0.05 + rnd() * (x > 0.55 && x < 0.75 ? 0.2 : 0.12) });
  rnd();
  x += w + rnd() * 0.004;
}
const STREET: { x: number; w: number; h: number; tree: boolean }[] = [];
for (let x = 0; x < 1.02; ) {
  const w = 0.03 + rnd() * 0.05;
  STREET.push({ x, w, h: 0.04 + rnd() * 0.09, tree: rnd() > 0.55 });
  x += w + 0.002;
}
const SENSOR_X = [0.14, 0.33, 0.52, 0.7, 0.88];
const CARS = Array.from({ length: 14 }, () => ({ x: rnd(), v: 0.012 + rnd() * 0.02, dir: rnd() > 0.5 ? 1 : -1, c: rnd() > 0.7 ? '#2F5BD9' : '#3A4248' }));
const SMOKE = Array.from({ length: 90 }, () => ({ a: rnd(), o: rnd() }));

function charminar(c: CanvasRenderingContext2D, x: number, base: number, w: number, color: string) {
  c.fillStyle = color;
  const bw = 0.07 * w;
  const bh = 0.09 * w;
  c.fillRect(x - bw / 2, base - bh, bw, bh);
  for (const off of [-bw / 2, bw / 2 - 0.006 * w]) {
    c.fillRect(x + off, base - bh * 1.75, 0.006 * w, bh * 1.75);
    c.beginPath();
    c.arc(x + off + 0.003 * w, base - bh * 1.75, 0.005 * w, 0, 7);
    c.fill();
  }
  c.globalCompositeOperation = 'destination-out';
  c.beginPath();
  c.ellipse(x, base - bh * 0.32, bw * 0.2, bh * 0.36, 0, Math.PI, 0);
  c.rect(x - bw * 0.2, base - bh * 0.32, bw * 0.4, bh * 0.32);
  c.fill();
  c.globalCompositeOperation = 'source-over';
}

export function drawScene(c: CanvasRenderingContext2D, w: number, h: number, st: SceneState, t: number) {
  const horizon = h * 0.62;
  const sky = c.createLinearGradient(0, 0, 0, horizon);
  sky.addColorStop(0, '#DCE4EA');
  sky.addColorStop(1, '#F1EEE7');
  c.fillStyle = sky;
  c.fillRect(0, 0, w, h);

  c.fillStyle = 'rgba(255,255,255,.85)';
  c.beginPath();
  c.arc(w * 0.78, h * 0.2, w * 0.035, 0, 7);
  c.fill();
  c.fillStyle = 'rgba(255,255,255,.55)';
  for (let i = 0; i < 6; i++) {
    const cx = (((i * 0.21 + t * 0.004) % 1.2) - 0.1) * w;
    c.beginPath();
    c.ellipse(cx, h * (0.1 + (i % 3) * 0.07), w * 0.08, h * 0.022, 0, 0, 7);
    c.fill();
  }

  c.fillStyle = '#C3CCD3';
  c.beginPath();
  c.moveTo(0, horizon);
  HILLS.forEach((p) => c.lineTo(p.x * w, horizon - p.h * h));
  c.lineTo(w, horizon);
  c.fill();

  // industrial stack + plume, far right
  const stack = w * 0.9;
  c.fillStyle = '#9AA6B0';
  c.fillRect(stack - w * 0.03, horizon - h * 0.07, w * 0.06, h * 0.07);
  for (const off of [-0.018, 0.004, 0.022]) c.fillRect(stack + off * w, horizon - h * 0.19, w * 0.007, h * 0.12);
  if (st.plume > 0.01) {
    for (const p of SMOKE) {
      const f = (p.a + t * 0.05) % 1;
      const px = stack + 0.004 * w - f * w * 0.32 * st.plume - Math.sin(f * 6 + p.o * 6) * w * 0.01;
      const py = horizon - h * 0.19 - f * h * 0.12 + Math.sin(f * 4 + p.o) * h * 0.01;
      c.fillStyle = `rgba(110,98,86,${(1 - f) * 0.35 * st.plume})`;
      c.beginPath();
      c.arc(px, py, w * (0.006 + f * 0.022), 0, 7);
      c.fill();
    }
  }

  c.fillStyle = '#A4AFB8';
  SKYLINE.forEach((b) => {
    if (b.x <= 0.82) c.fillRect(b.x * w, horizon - b.h * h, b.w * w, b.h * h);
  });
  c.fillRect(w * 0.62, horizon - h * 0.36, w * 0.004, h * 0.36);
  c.fillRect(w * 0.612, horizon - h * 0.3, w * 0.02, h * 0.012);
  charminar(c, w * 0.3, horizon, w, '#8A96A1');

  const haze = c.createLinearGradient(0, horizon - h * 0.45, 0, horizon + h * 0.05);
  haze.addColorStop(0, `rgba(${st.hazeColor},0)`);
  haze.addColorStop(1, `rgba(${st.hazeColor},${0.62 * st.haze})`);
  c.fillStyle = haze;
  c.fillRect(0, 0, w, horizon + h * 0.05);

  // street level
  const road = h * 0.8;
  c.fillStyle = '#E8E4DC';
  c.fillRect(0, horizon, w, h - horizon);
  STREET.forEach((b) => {
    if (b.tree) {
      c.fillStyle = '#7E8F7E';
      for (let i = 0; i < 3; i++) {
        c.beginPath();
        c.arc((b.x + b.w * (0.25 + i * 0.25)) * w, road - b.h * h * 0.55 - (i % 2) * h * 0.012, b.w * w * 0.28, 0, 7);
        c.fill();
      }
      c.fillStyle = '#6B5F52';
      c.fillRect((b.x + b.w / 2) * w - 2, road - b.h * h * 0.3, 4, b.h * h * 0.3);
    } else {
      c.fillStyle = '#6F7C88';
      c.fillRect(b.x * w, road - b.h * h, b.w * w, b.h * h);
      c.fillStyle = 'rgba(241,238,231,.55)';
      for (let y = road - b.h * h + 8; y < road - 8; y += 12)
        for (let x = b.x * w + 6; x < (b.x + b.w) * w - 8; x += 10) c.fillRect(x, y, 4, 5);
    }
  });
  c.fillStyle = '#3A4248';
  c.fillRect(0, road, w, h * 0.07);
  c.fillStyle = 'rgba(241,238,231,.6)';
  for (let x = ((t * 40) % 60) - 60; x < w; x += 60) c.fillRect(x, road + h * 0.034, 26, 2);
  CARS.forEach((car, i) => {
    if (i % 2 && i / CARS.length < st.calm) return; // calmer street: half the traffic diverted
    const f = (((car.x + t * car.v * car.dir * 0.5) % 1) + 1) % 1;
    c.fillStyle = car.c;
    c.fillRect(f * w, road + (car.dir > 0 ? h * 0.012 : h * 0.045), w * 0.022, h * 0.014);
  });
  c.fillStyle = '#D9D4CA';
  c.fillRect(0, road + h * 0.07, w, h);
  c.fillStyle = `rgba(${st.hazeColor},${0.18 * st.haze})`;
  c.fillRect(0, 0, w, h);

  if (st.sensors > 0.01) {
    SENSOR_X.forEach((sx, i) => {
      const a = Math.min(1, Math.max(0, st.sensors * 5 - i));
      if (!a) return;
      const blk = STREET.find((b) => sx >= b.x && sx <= b.x + b.w) ?? STREET[0];
      const top = road - blk.h * h * (blk.tree ? 0.2 : 1);
      const head = top - h * 0.06;
      c.globalAlpha = a;
      c.strokeStyle = '#16191B';
      c.lineWidth = 2;
      c.beginPath();
      c.moveTo(sx * w, top);
      c.lineTo(sx * w, head);
      c.stroke();
      c.fillStyle = '#F5F3EE';
      c.fillRect(sx * w - 7, head - 10, 14, 12);
      c.fillStyle = st.sensorColor;
      c.beginPath();
      c.arc(sx * w, head - 4, 3, 0, 7);
      c.fill();
      const phase = (t * 0.7 + i * 0.2) % 1;
      c.strokeStyle = `rgba(47,91,217,${0.5 * (1 - phase)})`;
      c.lineWidth = 1.2;
      c.beginPath();
      c.arc(sx * w, head - 4, 8 + phase * 22, 0, 7);
      c.stroke();
      c.globalAlpha = 1;
    });
  }

  if (st.traj > 0.01) {
    c.setLineDash([6, 6]);
    c.lineDashOffset = -t * 30;
    c.strokeStyle = '#16191B';
    c.lineWidth = 1.6;
    c.beginPath();
    const x0 = stack;
    const y0 = horizon - h * 0.2;
    const x1 = w * 0.33;
    const y1 = road - h * 0.12;
    const steps = 60;
    const n = Math.floor(steps * st.traj);
    for (let i = 0; i <= n; i++) {
      const f = i / steps;
      const x = x0 + (x1 - x0) * f;
      const y = y0 + (y1 - y0) * f - Math.sin(f * Math.PI) * h * 0.14;
      if (i) c.lineTo(x, y);
      else c.moveTo(x, y);
    }
    c.stroke();
    c.setLineDash([]);
  }
}

const NUM_KEYS = ['haze', 'sensors', 'plume', 'traj', 'calm'] as const;

/**
 * Draws the scene into `canvasRef` every frame while it is on screen. `target` is read each frame and the
 * drawn state eases toward it, so callers just mutate `target.current` (the story does this per step).
 */
export function useScene(canvasRef: React.RefObject<HTMLCanvasElement | null>, target: React.RefObject<SceneState>, still: boolean) {
  const current = useRef<SceneState>({ ...target.current });
  useEffect(() => {
    const cv = canvasRef.current;
    if (!cv) return;
    const ctx = cv.getContext('2d');
    if (!ctx) return;
    let w = 0;
    let h = 0;
    let visible = true;
    const resize = () => {
      const r = cv.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      cv.width = Math.max(1, r.width * dpr);
      cv.height = Math.max(1, r.height * dpr);
      w = r.width;
      h = r.height;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (still) frame(0);
    };
    const ro = new ResizeObserver(resize);
    ro.observe(cv);
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(cv);
    let raf = 0;
    let restart = target.current.restart;
    function frame(ms: number) {
      const cur = current.current;
      const tgt = target.current;
      if (tgt.restart !== restart) {
        restart = tgt.restart;
        cur.traj = 0;
      }
      for (const k of NUM_KEYS) cur[k] = still ? tgt[k] : cur[k] + (tgt[k] - cur[k]) * 0.06;
      cur.hazeColor = tgt.hazeColor;
      cur.sensorColor = tgt.sensorColor;
      if (w && h) drawScene(ctx!, w, h, cur, still ? 0 : ms / 1000);
    }
    const loop = (ms: number) => {
      if (visible) frame(ms);
      raf = requestAnimationFrame(loop);
    };
    resize();
    if (!still) raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
    };
  }, [canvasRef, target, still]);
}

/** Pixel-dissolve over a canvas: squares of `color` fade out left to right (hero load, story step change). */
export function pixelReveal(cv: HTMLCanvasElement, color = '#F5F3EE', cols = 14) {
  const ctx = cv.getContext('2d');
  if (!ctx) return;
  const r = cv.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  cv.width = r.width * dpr;
  cv.height = r.height * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const size = r.width / cols;
  const cells: { x: number; y: number; d: number }[] = [];
  for (let y = 0; y < Math.ceil(r.height / size); y++)
    for (let x = 0; x < cols; x++) cells.push({ x: x * size, y: y * size, d: Math.random() * 0.55 + (x / cols) * 0.25 });
  const start = performance.now();
  const tick = (now: number) => {
    const f = (now - start) / 900;
    ctx.clearRect(0, 0, r.width, r.height);
    let any = false;
    for (const cell of cells) {
      const a = 1 - Math.min(1, Math.max(0, (f - cell.d) / 0.22));
      if (a > 0) {
        any = true;
        ctx.globalAlpha = a;
        ctx.fillStyle = color;
        ctx.fillRect(cell.x, cell.y, size + 1, size + 1);
      }
    }
    ctx.globalAlpha = 1;
    if (any) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
