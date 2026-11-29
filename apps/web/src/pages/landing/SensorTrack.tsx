// "The air, made visible" — the landing's opening track. A pinned 620vh scroll scene:
//   hero    a 3D VayuNetra sensor drops onto a plinth over a smoggy city; the cursor wipes the smog away
//   sense   the five pollutants it reads
//   phone   the alert it sends, in English / తెలుగు / हिन्दी
//   night   the sensor on a pedestal in a dark room: "Every street, watched."
// Every number shown is live: the featured ward is the city's worst ward right now, and its peak / best hour
// come from A's NAQI forecast. Without WebGL the 3D sensor is skipped and the rest still plays.
import { useEffect, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { BAND_COLORS, bandForValue } from '@/lib/naqi/band';
import type { Lang, NaqiBand } from '@/contract/types';
import { seeded } from './scene';

export interface Featured {
  ward: string;
  value: number;
  band: NaqiBand;
  sub: { pm25?: number; pm10?: number; no2?: number };
  peak?: { h: number; v: number };
  best?: { h: number; v: number };
}

const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const prog = (v: number, a: number, b: number) => clamp((v - a) / (b - a));
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const ease = {
  outQuart: (t: number) => 1 - (1 - t) ** 4,
  outExpo: (t: number) => (t >= 1 ? 1 : 1 - 2 ** (-10 * t)),
  inOutQuart: (t: number) => (t < 0.5 ? 8 * t ** 4 : 1 - (-2 * t + 2) ** 4 / 2),
  inOutSine: (t: number) => -(Math.cos(Math.PI * t) - 1) / 2,
  outBack: (t: number) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2,
};

// ------------------------------------------------------------------ static art (seeded, built once)
const r = seeded(7);
function skylinePath(base: number, maxH: number, minW: number, maxW: number) {
  let d = `M0 600 L0 ${base}`;
  for (let x = 0; x < 1600; ) {
    const w = minW + r() * (maxW - minW);
    const h = r() * maxH;
    d += ` L${x} ${base - h} L${x + w} ${base - h}`;
    x += w;
  }
  return `${d} L1600 ${base} L1600 600 Z`;
}
const LAYERS = [skylinePath(330, 90, 30, 90), skylinePath(420, 150, 24, 70), skylinePath(560, 110, 40, 120)];
const charminar = (cx: number, b: number, s: number) =>
  `<rect x="${cx - 40 * s}" y="${b - 70 * s}" width="${80 * s}" height="${70 * s}"/><rect x="${cx - 44 * s}" y="${b - 150 * s}" width="${9 * s}" height="${150 * s}"/><rect x="${cx + 35 * s}" y="${b - 150 * s}" width="${9 * s}" height="${150 * s}"/><circle cx="${cx - 39.5 * s}" cy="${b - 152 * s}" r="${7 * s}"/><circle cx="${cx + 39.5 * s}" cy="${b - 152 * s}" r="${7 * s}"/><rect x="420" y="170" width="8" height="250"/><rect x="408" y="210" width="32" height="10"/>`;
const cityArt = (c: [string, string, string]) =>
  `<path d="${LAYERS[0]}" fill="${c[0]}"/><g fill="${c[1]}"><path d="${LAYERS[1]}"/>${charminar(1140, 420, 1.1)}</g><path d="${LAYERS[2]}" fill="${c[2]}"/>`;
const SMOG = cityArt(['#C8B9A3', '#B3A38B', '#9A8A72']);
const CLEAR = cityArt(['#C3D0D9', '#A9BAC6', '#8FA2B0']);
const NIGHT_LIGHTS = (() => {
  let h =
    '<path d="M0 200 L0 150 L30 150 L30 130 L60 130 L60 160 L95 160 L95 120 L120 120 L120 150 L170 150 L170 110 L190 110 L190 150 L240 150 L240 135 L280 135 L280 155 L330 155 L330 125 L360 125 L360 150 L400 150 L400 200 Z" fill="#141A24"/>';
  for (let i = 0; i < 160; i++)
    h += `<rect x="${(r() * 400).toFixed(1)}" y="${(112 + r() * 86).toFixed(1)}" width="${(1 + r() * 2).toFixed(1)}" height="${(1 + r() * 1.5).toFixed(1)}" fill="${r() > 0.8 ? '#9FB4D8' : '#E9C48D'}" opacity="${(0.35 + r() * 0.6).toFixed(2)}"/>`;
  return h;
})();
/** A torn "brush" edge for the opening wipe: an opaque right half and a ragged stroked left edge. */
function brushMask(): string {
  const cv = document.createElement('canvas');
  cv.width = 900;
  cv.height = 1100;
  const c = cv.getContext('2d');
  if (!c) return '';
  c.fillStyle = '#000';
  c.fillRect(560, 0, 340, 1100);
  for (let y = 0; y < 1100; ) {
    const h = 3 + Math.random() * 16;
    const x = Math.random() * 520 + 20 * Math.sin(y / 60);
    c.globalAlpha = 0.55 + Math.random() * 0.45;
    c.fillRect(x, y, 900 - x, h);
    for (let k = 0; k < 4; k++) {
      c.globalAlpha = Math.random() * 0.5;
      c.fillRect(x - Math.random() * 90, y + Math.random() * h, Math.random() * 90, 1 + Math.random() * 2);
    }
    y += h * (0.6 + Math.random() * 0.5);
  }
  return cv.toDataURL('image/png');
}

// ------------------------------------------------------------------ 3D sensor
function buildSensor() {
  const body = new THREE.MeshPhysicalMaterial({ color: 0xf1ede8, roughness: 0.38, clearcoat: 0.6, clearcoatRoughness: 0.35 });
  const core = new THREE.MeshPhysicalMaterial({ color: 0x9a9690, roughness: 0.6, metalness: 0.1 });
  const metal = new THREE.MeshStandardMaterial({ color: 0xb89a63, roughness: 0.28, metalness: 1 });
  const ringMat = new THREE.MeshBasicMaterial({ color: 0xf29c33, toneMapped: false });
  const lathe = (pts: number[][], mat: THREE.Material) => {
    const m = new THREE.Mesh(new THREE.LatheGeometry(pts.map(([x, y]) => new THREE.Vector2(x, y)), 96), mat);
    m.castShadow = m.receiveShadow = true;
    return m;
  };
  const sensor = new THREE.Group();
  sensor.add(lathe([[0, 0], [0.62, 0], [0.66, 0.03], [0.67, 0.1], [0.67, 0.52], [0.64, 0.56], [0, 0.56]], body));
  const ring = new THREE.Mesh(new THREE.CylinderGeometry(0.675, 0.675, 0.07, 96, 1, true), ringMat);
  ring.position.y = 0.36;
  sensor.add(ring);
  const torus = new THREE.Mesh(new THREE.TorusGeometry(0.3, 0.025, 12, 64), metal);
  torus.rotation.x = Math.PI / 2;
  torus.position.y = 0.005;
  sensor.add(torus);
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.34, 1.5, 48), core);
  stem.position.y = 1.3;
  stem.castShadow = true;
  sensor.add(stem);
  for (let i = 0; i < 12; i++) {
    const a = 0.62 + i * 0.123;
    sensor.add(lathe([[0.36, a + 0.07], [0.6, a + 0.02], [0.66, a], [0.65, a - 0.015], [0.58, a + 0.005], [0.36, a + 0.05]], body));
  }
  sensor.add(lathe([[0, 2.14], [0.5, 2.12], [0.64, 2.06], [0.66, 2.02], [0.6, 2], [0.36, 2], [0, 2]], body));
  const antenna = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.34, 16), metal);
  antenna.position.set(0.24, 2.3, 0);
  sensor.add(antenna);
  const tip = new THREE.Mesh(new THREE.SphereGeometry(0.055, 24, 16), metal);
  tip.position.set(0.24, 2.48, 0);
  sensor.add(tip);
  return { sensor, ringMat };
}

type Pose = { x: number; y: number; s: number };
const mix = (a: Pose, b: Pose, t: number): Pose => ({ x: lerp(a.x, b.x, t), y: lerp(a.y, b.y, t), s: lerp(a.s, b.s, t) });

// ------------------------------------------------------------------ component
export function SensorTrack({ featured, webgl, reduced, onDark }: { featured?: Featured; webgl: boolean; reduced: boolean; onDark: (dark: boolean) => void }) {
  const { t, i18n } = useTranslation();
  const root = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const data = useRef(featured);
  const darkCb = useRef(onDark);
  useEffect(() => {
    data.current = featured;
    darkCb.current = onDark;
  });

  useEffect(() => {
    void i18n.loadLanguages(['en', 'hi', 'te']);
  }, [i18n]);

  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const $ = <T extends HTMLElement>(s: string) => el.querySelector<T>(s)!;
    const $$ = (s: string) => [...el.querySelectorAll<HTMLElement>(s)];
    const city = $('.st-city');
    const brush = brushMask();
    if (brush && !reduced) city.style.setProperty('--brush', `url(${brush})`);
    else city.classList.add('done');

    // three.js scene (optional)
    let renderer: THREE.WebGLRenderer | null = null;
    let scene: THREE.Scene | null = null;
    let camera: THREE.PerspectiveCamera | null = null;
    let group: THREE.Group | null = null;
    let sensor: THREE.Group | null = null;
    let ringMat: THREE.MeshBasicMaterial | null = null;
    let plinth: THREE.Mesh | null = null;
    let pedestal: THREE.Mesh | null = null;
    let ground: THREE.Mesh<THREE.PlaneGeometry, THREE.ShadowMaterial> | null = null;
    let key: THREE.DirectionalLight | null = null;
    const poses: Record<'drop' | 'hero' | 'sense' | 'phone' | 'pedestal', Pose> = {
      drop: { x: 0, y: 5.5, s: 1 },
      hero: { x: 0, y: -2.55, s: 1.22 },
      sense: { x: 0, y: -2.6, s: 1.25 },
      phone: { x: 2.3, y: -1.7, s: 0.95 },
      pedestal: { x: 0, y: -1.25, s: 0.8 },
    };
    if (webgl && canvas.current) {
      try {
        renderer = new THREE.WebGLRenderer({ canvas: canvas.current, antialias: true, alpha: true });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        renderer.setClearColor(0, 0);
        renderer.outputColorSpace = THREE.SRGBColorSpace;
        renderer.toneMapping = THREE.ACESFilmicToneMapping;
        renderer.shadowMap.enabled = true;
        renderer.shadowMap.type = THREE.PCFSoftShadowMap;
        scene = new THREE.Scene();
        const pmrem = new THREE.PMREMGenerator(renderer);
        scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
        camera = new THREE.PerspectiveCamera(28, 1, 0.1, 100);
        camera.position.set(0, 0.35, 14);
        key = new THREE.DirectionalLight(0xfff4e4, 2.2);
        key.position.set(-4, 7, 6);
        key.castShadow = true;
        key.shadow.mapSize.set(2048, 2048);
        key.shadow.radius = 6;
        key.shadow.bias = -4e-4;
        Object.assign(key.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5, near: 1, far: 30 });
        scene.add(key, key.target);
        const rim = new THREE.DirectionalLight(0xb9c6ff, 0.9);
        rim.position.set(5, 3, -4);
        scene.add(rim, new THREE.HemisphereLight(0xffffff, 0x8a7f70, 0.35));
        ({ sensor, ringMat } = buildSensor());
        group = new THREE.Group();
        group.add(sensor);
        scene.add(group);
        plinth = new THREE.Mesh(new THREE.BoxGeometry(2, 3, 2), new THREE.MeshStandardMaterial({ color: 0xcfc5b8, roughness: 0.95 }));
        plinth.castShadow = plinth.receiveShadow = true;
        scene.add(plinth);
        pedestal = new THREE.Mesh(
          new THREE.LatheGeometry(
            [[0, 0], [1.35, 0], [1.35, 0.12], [1.15, 0.2], [1, 0.5], [0.95, 2.6], [1.25, 2.72], [1.3, 2.85], [0, 2.85]].map(([x, y]) => new THREE.Vector2(x, y)),
            96,
          ),
          new THREE.MeshStandardMaterial({ color: 0x5a3b26, roughness: 0.55, metalness: 0.05 }),
        );
        pedestal.castShadow = pedestal.receiveShadow = true;
        pedestal.scale.setScalar(0.7);
        scene.add(pedestal);
        ground = new THREE.Mesh(new THREE.PlaneGeometry(8, 8), new THREE.ShadowMaterial({ opacity: 0.22 }));
        ground.rotation.x = -Math.PI / 2;
        ground.receiveShadow = true;
        scene.add(ground);
      } catch {
        renderer = null;
      }
    }

    const resize = () => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      const narrow = w / h < 0.8;
      Object.assign(poses.hero, narrow ? { s: 0.82, y: -2 } : { s: 1.22, y: -2.55 });
      Object.assign(poses.phone, narrow ? { x: 1.35, y: -3.9, s: 0.5 } : { x: 2.3, y: -1.7, s: 0.95 });
      Object.assign(poses.pedestal, narrow ? { y: -1.9, s: 0.62 } : { y: -1.25, s: 0.8 });
      if (renderer && camera) {
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.fov = narrow ? 40 : 28;
        camera.updateProjectionMatrix();
      }
    };
    window.addEventListener('resize', resize);
    resize();

    // pointer: cursor clears the smog; the scene tilts a little toward it
    const touch = matchMedia('(hover: none)').matches;
    const cur = { x: -9999, y: -9999, tx: -9999, ty: -9999, seen: false };
    const tilt = { x: 0, y: 0, tx: 0, ty: 0 };
    const onMove = (e: PointerEvent) => {
      if (!cur.seen && cur.tx === -9999) {
        cur.x = e.clientX;
        cur.y = e.clientY;
      }
      cur.seen = true;
      cur.tx = e.clientX;
      cur.ty = e.clientY;
      tilt.tx = (e.clientX / window.innerWidth - 0.5) * 2;
      tilt.ty = (e.clientY / window.innerHeight - 0.5) * 2;
    };
    window.addEventListener('pointermove', onMove, { passive: true });

    const start = performance.now();
    const wipe = { on: false, t0: 0, done: reduced };
    let smooth = 0;
    let clearMix = 0;
    let lastDark = false; // the track's own night styling
    let navDark = false; // what the nav was last told
    const setNav = (d: boolean) => {
      if (d === navDark) return;
      navDark = d;
      darkCb.current?.(d);
    };
    let lastStep = -1;
    const index = $$('.st-index a');
    const badges = $$('.st-badge');
    const alerts = $$('.st-alert');
    const col = new THREE.Color();
    const colA = new THREE.Color();
    const colB = new THREE.Color();
    let raf = 0;

    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      const rect = el.getBoundingClientRect();
      const span = Math.max(1, rect.height - window.innerHeight);
      const p = clamp(-rect.top / span);
      const off = rect.bottom < -50 || rect.top > window.innerHeight + 50;
      // off screen: idle, and drop the canvas from compositing so it costs nothing
      if (canvas.current) canvas.current.style.visibility = off ? 'hidden' : '';
      // Once the track has scrolled out from under the nav, the nav sits on the next (light) section:
      // hand dark mode back before idling, or a dark nav sticks over the rest of the page.
      if (off || rect.bottom < 90) setNav(false);
      if (off) return;
      smooth = reduced ? p : smooth + (p - smooth) * 0.075;
      const T = 2.6 + smooth * 10; // story clock: 2.6 hero → 12.6 end
      const intro = reduced ? 9 : (now - start) / 1000;

      // opening brush wipe across the city
      const w = window.innerWidth;
      const h = window.innerHeight;
      if (!wipe.done) {
        if (!wipe.on) {
          wipe.on = true;
          wipe.t0 = now;
          el.classList.add('is-in');
        }
        const k = 1 - (1 - clamp((now - wipe.t0) / 2300)) ** 1.75;
        const ew = 0.818 * h;
        city.style.setProperty('--ew', `${ew}px`);
        city.style.setProperty('--ix', `${w - k * (w + ew)}px`);
        if (k >= 1) {
          wipe.done = true;
          city.classList.add('done');
        }
      } else el.classList.add('is-in');

      // cursor (touch: a slow automatic sweep)
      if (touch && !cur.seen && wipe.done) {
        const s = Math.sin(now / 1500);
        cur.tx = w * (0.5 + 0.32 * s);
        cur.ty = h * (0.6 - 0.08 * s);
        if (cur.x === -9999) {
          cur.x = cur.tx;
          cur.y = cur.ty;
        }
      }
      if (cur.tx !== -9999) {
        cur.x += (cur.tx - cur.x) * 0.1;
        cur.y += (cur.ty - cur.y) * 0.1;
        city.style.setProperty('--mx', `${cur.x.toFixed(1)}px`);
        city.style.setProperty('--my', `${cur.y.toFixed(1)}px`);
      }

      // sensor pose through the chapters
      const dropK = ease.outQuart(prog(intro, 0.15, 1.25));
      let pose = mix(poses.drop, poses.hero, dropK);
      const kSense = ease.inOutQuart(prog(T, 2.9, 4.2));
      const kPhone = ease.inOutQuart(prog(T, 5.7, 7.1));
      const kNight = ease.inOutQuart(prog(T, 8.7, 10.15));
      if (T > 2.9) pose = mix(poses.hero, poses.sense, kSense);
      if (T > 5.7) pose = mix(poses.sense, poses.phone, kPhone);
      if (T > 8.7) pose = mix(poses.phone, poses.pedestal, kNight);

      // is the cursor near the sensor? then the card shows the ward's best hour ("on a clear day")
      let near: number;
      if (camera) {
        const v = new THREE.Vector3(pose.x, pose.y + pose.s, 0).project(camera);
        const sx = ((v.x + 1) / 2) * w;
        const sy = ((1 - v.y) / 2) * h;
        near = T < 3 && Math.hypot(cur.x - sx, cur.y - sy) < Math.min(460, Math.max(150, w * 0.232)) * 0.7 ? 1 : 0;
      } else near = T < 3 && cur.x > 0 && Math.hypot(cur.x - w / 2, cur.y - h * 0.62) < w * 0.16 ? 1 : 0;
      clearMix += (near - clearMix) * 0.06;
      const f = data.current;
      const cleanV = f?.best?.v ?? f?.value ?? 0;
      const shown = f ? Math.round(lerp(f.value, cleanV, ease.inOutSine(clearMix))) : null;
      const aqiEl = $('.st-aqi');
      aqiEl.textContent = shown === null ? '–' : String(shown);
      const clear = clearMix > 0.5 && f?.best;
      const bandNow = f ? bandForValue(clear ? cleanV : f.value) : undefined;
      const bandEl = $('.st-band');
      const bandText = !f
        ? t('landing.track.card_loading')
        : clear
          ? t('landing.track.card_best', { band: t(`naqi_band.${bandNow}`), hour: hourLabel(f.best!.h) })
          : f.peak
            ? t('landing.track.card_peak', { band: t(`naqi_band.${bandNow}`), hour: hourLabel(f.peak.h) })
            : t(`naqi_band.${bandNow}`);
      if (bandEl.textContent !== bandText) bandEl.textContent = bandText;
      if (bandNow) $('.st-bar').style.setProperty('--b', BAND_COLORS[bandNow].fill);
      if (shown !== null) $('.st-bar i').style.width = `${Math.min(100, (shown / 500) * 100)}%`;

      // ring colour: live band → clear band → "reading" blue → verified green, flickers awake at night
      colA.set(f ? BAND_COLORS[f.band].fill : '#F29C33');
      colB.set(f?.best ? BAND_COLORS[bandForValue(f.best.v)].fill : '#A3C853');
      col.copy(colA).lerp(colB, clearMix);
      if (T > 2.9) col.lerp(colB.set('#6E93FF'), kSense * (1 - kNight));
      if (T > 8.7) col.lerp(colB.set('#55A84F'), kNight);
      const n = prog(T, 9.75, 10.65);
      let glow = 0.9;
      if (T > 8.7) glow = n <= 0 ? 0.05 : n < 0.12 ? lerp(0, 1.1, n / 0.12) : n < 0.2 ? 0.15 : n < 0.3 ? 1.15 : n < 0.36 ? 0.55 : lerp(0.85, 1.1, (n - 0.36) / 0.64);
      if (ringMat) ringMat.color.copy(col).multiplyScalar(0.35 + clamp(glow, 0, 1.15) * 0.6);
      $('.st-bloom').style.opacity = String(T > 8.7 ? clamp(glow - 0.1) * 0.9 : 0);

      if (renderer && scene && camera && group && sensor && plinth && pedestal && ground && key) {
        tilt.x += (tilt.tx - tilt.x) * 0.05;
        tilt.y += (tilt.ty - tilt.y) * 0.05;
        group.position.set(pose.x, pose.y, 0);
        group.scale.setScalar(pose.s);
        group.visible = intro > 0.1;
        sensor.rotation.y = (reduced ? 0 : (now / 1000) * 0.18) + tilt.x * 0.5 + (T > 2.9 && T < 7 ? kSense * Math.PI * 0.5 : 0);
        group.rotation.z = tilt.x * -0.04;
        group.rotation.x = tilt.y * 0.05;
        const kPlinth = ease.inOutQuart(prog(T, 2.9, 3.9));
        plinth.position.set(0, poses.hero.y - 1.5 - kPlinth * 5, 0);
        plinth.visible = kPlinth < 1;
        pedestal.position.set(0, poses.pedestal.y - 2.85 * 0.7 - (1 - ease.inOutQuart(prog(T, 8.7, 9.9))) * 6, 0);
        pedestal.visible = T > 8.6;
        ground.position.set(pose.x, pose.y + 0.002, 0);
        ground.material.opacity = 0.22 * (1 - prog(T, 2.9, 3.3) + prog(T, 5.9, 6.6));
        key.target.position.set(pose.x, pose.y, 0);
        key.position.set(pose.x - 4, pose.y + 7, 6);
        camera.position.x = tilt.x * 0.25;
        camera.position.y = 0.35 + tilt.y * 0.15;
        camera.lookAt(0, 0, 0);
        renderer.render(scene, camera);
      }

      // DOM chapters
      const kOut = ease.inOutQuart(prog(T, 2.9, 3.9));
      city.style.opacity = String(1 - kOut);
      const head = $('.st-headline');
      head.style.opacity = String(1 - kOut);
      head.style.transform = `translateY(${-kOut * 40}px)`;
      const hero = $('.st-hero');
      const kHero = prog(T, 2.75, 3.3);
      hero.style.opacity = String(1 - kHero);
      hero.style.transform = `translateY(${-kHero * 24}px)`;
      hero.style.pointerEvents = T < 3 ? 'auto' : 'none';
      const kCopy = ease.outQuart(prog(T, 3.6, 4.4)) * (1 - prog(T, 5.6, 6.1));
      const sense = $('.st-sense');
      sense.style.opacity = String(kCopy);
      sense.style.transform = `translateY(${(1 - kCopy) * 20}px)`;
      badges.forEach((b, i) => {
        const s = Math.max(0, ease.outBack(prog(T, 3.95 + i * 0.18, 4.5 + i * 0.18)) * (1 - ease.inOutQuart(prog(T, 5.6, 6.2))));
        b.style.transform = `translate(-50%,-50%) scale(${s})`;
        b.style.opacity = s > 0.01 ? '1' : '0';
      });
      const kPh = ease.outQuart(prog(T, 6.2, 7.2)) * (1 - ease.inOutQuart(prog(T, 8.55, 9.1)));
      const phone = $('.st-phone');
      phone.style.opacity = String(kPh);
      phone.style.transform = `translateY(${(1 - kPh) * 6}vh) rotate(${(1 - kPh) * -4}deg)`;
      const tell = $('.st-tell');
      tell.style.opacity = String(kPh);
      tell.style.transform = `translateY(${(1 - kPh) * 20}px)`;
      alerts.forEach((a, i) => {
        const k = ease.outQuart(prog(T, 7 + i * 0.22, 7.7 + i * 0.22));
        a.style.opacity = String(k);
        a.style.transform = `translateX(${(1 - k) * -18}px)`;
      });
      $('.st-night').style.clipPath = `inset(${(1 - kNight) * 100}% 0 0 0)`;
      const dark = kNight > 0.55;
      if (dark !== lastDark) {
        lastDark = dark;
        el.classList.toggle('dark', dark);
      }
      setNav(dark && rect.bottom >= 90);
      const step = T < 3.3 ? 0 : T < 5.9 ? 1 : T < 8.9 ? 2 : 3;
      if (step !== lastStep) {
        lastStep = step;
        index.forEach((a, i) => a.toggleAttribute('aria-current', i === step));
      }
      const kFinal = ease.outQuart(prog(T, 10, 11));
      const fin = $('.st-final');
      fin.style.opacity = String(kFinal);
      fin.style.transform = `translateY(${(1 - kFinal) * 2.5}vh)`;
      fin.style.pointerEvents = kFinal > 0.6 ? 'auto' : 'none';
    };
    const hourLabel = (hr: number) => new Intl.DateTimeFormat(i18n.language, { hour: 'numeric' }).format(new Date(2025, 0, 1, hr));
    raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', resize);
      window.removeEventListener('pointermove', onMove);
      if (navDark) darkCb.current?.(false);
      scene?.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose();
        const mat = m.material as THREE.Material | THREE.Material[] | undefined;
        if (Array.isArray(mat)) mat.forEach((x) => x.dispose());
        else mat?.dispose();
      });
      renderer?.dispose();
    };
  }, [webgl, reduced, t, i18n]);

  const goTo = (p: number) => {
    const el = root.current;
    if (!el) return;
    const top = el.getBoundingClientRect().top + window.scrollY;
    window.scrollTo({ top: top + p * (el.offsetHeight - window.innerHeight), behavior: reduced ? 'auto' : 'smooth' });
  };

  // alerts on the phone: the same message in each language, with the live ward and hours
  const alertsText = useMemo(() => {
    const f = featured;
    return (['en', 'te', 'hi'] as Lang[]).map((lang) => {
      const ft = i18n.getFixedT(lang);
      const hour = (h: number) => new Intl.DateTimeFormat(lang, { hour: 'numeric' }).format(new Date(2025, 0, 1, h));
      if (!f?.peak || !f.best) return { lang, text: ft('landing.track.alert_none', { ward: f?.ward ?? '…' }) };
      return {
        lang,
        text: ft('landing.track.alert', { ward: f.ward, band: ft(`naqi_band.${bandForValue(f.peak.v)}`), peak: hour(f.peak.h), best: hour(f.best.h) }),
      };
    });
    // re-run when other languages finish loading
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [featured, i18n, i18n.language]);

  const now = new Date();
  const clock = new Intl.DateTimeFormat(i18n.language, { hour: 'numeric', minute: '2-digit' }).format(now);
  const date = new Intl.DateTimeFormat(i18n.language, { weekday: 'long', day: 'numeric', month: 'long' }).format(now);
  const sub = featured?.sub ?? {};
  const POLLUTANTS = ['pm25', 'pm10', 'no2', 'so2', 'o3'] as const;
  const BADGE_POS = [
    [23, 30],
    [16, 62],
    [77, 30],
    [84, 62],
    [70, 84],
  ];

  return (
    <div ref={root} className="st-track" id="air">
      <div className="st-view">
        <div className="st-layer st-city" aria-hidden>
          <div className="st-c st-smog">
            <div className="st-sun" />
            <svg viewBox="0 0 1600 600" preserveAspectRatio="xMidYMax slice" dangerouslySetInnerHTML={{ __html: SMOG }} />
          </div>
          <div className="st-c st-clear">
            <div className="st-sun" />
            <svg viewBox="0 0 1600 600" preserveAspectRatio="xMidYMax slice" dangerouslySetInnerHTML={{ __html: CLEAR }} />
          </div>
        </div>
        <div className="st-headline">
          <h1 className="serif">
            <span className="l1 rv">{t('landing.track.h1_1')}</span>
            <span className="l2 wonk rv">{t('landing.track.h1_2')}</span>
          </h1>
        </div>
        <div className="st-layer st-night" aria-hidden>
          <div className="win">
            <div className="moon" />
            <svg className="lights" viewBox="0 0 400 200" preserveAspectRatio="none" dangerouslySetInnerHTML={{ __html: NIGHT_LIGHTS }} />
          </div>
          <svg className="plant" viewBox="0 0 200 400">
            <path d="M100 400 C100 300 96 220 70 120 M100 400 C104 300 120 200 150 90 M100 400 C98 320 80 260 30 210 M100 400 C104 330 130 280 180 250" stroke="#1C1A14" strokeWidth="4" fill="none" />
            <g fill="#1E2218">
              <ellipse cx="70" cy="110" rx="26" ry="60" transform="rotate(-18 70 110)" />
              <ellipse cx="152" cy="84" rx="24" ry="58" transform="rotate(22 152 84)" />
              <ellipse cx="28" cy="206" rx="22" ry="50" transform="rotate(-48 28 206)" />
              <ellipse cx="180" cy="246" rx="22" ry="48" transform="rotate(50 180 246)" />
            </g>
            <rect x="62" y="340" width="76" height="60" rx="6" fill="#2A2620" />
          </svg>
          <div className="table" />
        </div>
        <div className="st-bloom" aria-hidden />
        {webgl && <canvas ref={canvas} className="st-gl" role="img" aria-label={t('landing.track.sensor_label')} />}

        <div className="st-hero">
          <div className="st-note a">
            <p>{t('landing.track.note')}</p>
            <small>
              <i />
              {t('landing.track.note_hint')}
            </small>
          </div>
          <div className="st-card glassy a" aria-live="polite" data-testid="featured-ward">
            <div className="top">
              <div>
                <div className="lab">{t('landing.track.card_label')}</div>
                <div className="nm">{featured?.ward ?? '…'}</div>
              </div>
              <div className="big st-aqi">{featured?.value ?? '–'}</div>
            </div>
            <div className="st-bar">
              <i />
            </div>
            <div className="st-band">{t('landing.track.card_loading')}</div>
            <div className="stats">
              <div>
                <b>{sub.pm25 ?? '–'}</b>
                <span>PM2.5</span>
              </div>
              <div>
                <b>{sub.pm10 ?? '–'}</b>
                <span>PM10</span>
              </div>
              <div>
                <b>{sub.no2 ?? '–'}</b>
                <span>NO₂</span>
              </div>
              <div>
                <b>1 h</b>
                <span>{t('landing.track.cycle')}</span>
              </div>
            </div>
          </div>
          {/* phones: the nav has no room for "Open the app", so the hero carries it */}
          <Link to="/app/welcome" className="nm-ghost st-mobile-cta a">
            {t('landing.open_app')}
          </Link>
        </div>

        <div className="st-sense">
          <h2 className="serif">
            {t('landing.track.sense_1')}
            <br />
            <span className="wonk">{t('landing.track.sense_2')}</span>
          </h2>
          <p>{t('landing.track.sense_3')}</p>
        </div>
        {POLLUTANTS.map((k, i) => (
          <div key={k} className="st-badge" style={{ left: `${BADGE_POS[i][0]}%`, top: `${BADGE_POS[i][1]}%` }}>
            <div className="ic">
              <BadgeIcon kind={k} />
            </div>
            <b>{{ pm25: 'PM2.5', pm10: 'PM10', no2: 'NO₂', so2: 'SO₂', o3: 'O₃' }[k]}</b>
            <span>{t(`landing.track.p_${k}`)}</span>
          </div>
        ))}

        <div className="st-phone" aria-label={t('landing.track.phone_label')}>
          <div className="screen">
            <div className="time">{clock}</div>
            <div className="date">{date}</div>
            {alertsText.map((a) => (
              <div className="st-alert" key={a.lang}>
                <div className="h">
                  <b>
                    <i style={featured ? { background: BAND_COLORS[featured.peak ? bandForValue(featured.peak.v) : featured.band].fill } : undefined} />
                    VayuNetra
                  </b>
                  <span>{t('landing.track.now')}</span>
                </div>
                <p lang={a.lang}>{a.text}</p>
              </div>
            ))}
          </div>
        </div>
        <div className="st-tell">
          <h2 className="serif">
            {t('landing.track.tell_1')}
            <br />
            <span className="wonk">{t('landing.track.tell_2')}</span>
          </h2>
          <p>{t('landing.track.tell_3')}</p>
        </div>

        <div className="st-final">
          <h2 className="serif">
            {t('landing.track.final_1')}
            <br />
            <span className="wonk">{t('landing.track.final_2')}</span>
          </h2>
          <div className="row">
            <a className="nm-cta" href="/authority/">
              {t('landing.cta_open_map')}
            </a>
            <a className="txt" href="#street">
              {t('landing.cta_street')}
            </a>
          </div>
        </div>

        <nav className="st-index" aria-label={t('landing.track.index_label')}>
          {(['air', 'reads', 'alerts', 'source'] as const).map((k, i) => (
            <a
              key={k}
              href="#air"
              onClick={(e) => {
                e.preventDefault();
                goTo([0, 0.3, 0.55, 0.98][i]);
              }}
            >
              <span>{t(`landing.track.idx_${k}`)}</span>0{i + 1}
            </a>
          ))}
        </nav>
      </div>
    </div>
  );
}

function BadgeIcon({ kind }: { kind: 'pm25' | 'pm10' | 'no2' | 'so2' | 'o3' }) {
  if (kind === 'pm25')
    return (
      <svg viewBox="0 0 48 48" aria-hidden>
        <g fill="#6B5E50">
          <circle cx="18" cy="20" r="6" />
          <circle cx="27" cy="16" r="5" />
          <circle cx="28" cy="27" r="6.5" />
          <circle cx="19" cy="30" r="4.5" />
        </g>
      </svg>
    );
  if (kind === 'pm10')
    return (
      <svg viewBox="0 0 48 48" aria-hidden>
        <g fill="#A08B74">
          <circle cx="17" cy="19" r="8" />
          <circle cx="30" cy="22" r="9" />
          <circle cx="22" cy="32" r="7" />
        </g>
      </svg>
    );
  const centre = { no2: ['#2F5BD9', 7, 21], so2: ['#D8B23A', 8.5, 21], o3: ['#D9472F', 6.5, 19] }[kind] as [string, number, number];
  return (
    <svg viewBox="0 0 48 48" aria-hidden>
      <path d={`M24 ${centre[2] + 1} L13 30 M24 ${centre[2] + 1} L35 30`} stroke="#B7B2A8" strokeWidth="2.4" />
      <circle cx="24" cy={centre[2]} r={centre[1]} fill={centre[0]} />
      <circle cx="13" cy="31" r="6.5" fill="#D9472F" />
      <circle cx="35" cy="31" r="6.5" fill="#D9472F" />
    </svg>
  );
}
