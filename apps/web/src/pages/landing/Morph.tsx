// "Smog has no edges" — a pinned section where 9,000 particles morph haze → city → lungs → leaf as you scroll.
import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { useMotionValueEvent, useScroll } from 'motion/react';
import * as THREE from 'three';
import { seeded } from './scene';

const COUNT = 9000;
const RES = 220;

/** Sample COUNT points from the opaque pixels of a 2D drawing, mapped into a 7×7 world square. */
function sample(draw: (c: CanvasRenderingContext2D, s: number) => void): Float32Array {
  const cv = document.createElement('canvas');
  cv.width = cv.height = RES;
  const c = cv.getContext('2d')!;
  c.fillStyle = '#fff';
  c.strokeStyle = '#fff';
  draw(c, RES);
  const data = c.getImageData(0, 0, RES, RES).data;
  const hits: number[] = [];
  for (let i = 0; i < RES * RES; i++) if (data[i * 4 + 3] > 128) hits.push(i);
  const out = new Float32Array(COUNT * 3);
  for (let i = 0; i < COUNT; i++) {
    const p = hits[(Math.random() * hits.length) | 0] ?? 0;
    out[i * 3] = ((p % RES) / RES - 0.5) * 7 + (Math.random() - 0.5) * 0.03;
    out[i * 3 + 1] = -((((p / RES) | 0) / RES) - 0.5) * 7;
    out[i * 3 + 2] = (Math.random() - 0.5) * 0.6;
  }
  return out;
}

function shapes(): Float32Array[] {
  const haze = new Float32Array(COUNT * 3);
  for (let i = 0; i < COUNT; i++) {
    const a = Math.random() * 6.28;
    const r = Math.pow(Math.random(), 0.6) * 3.6;
    haze[i * 3] = Math.cos(a) * r * 1.4;
    haze[i * 3 + 1] = Math.sin(a) * r * 0.55 + Math.sin(haze[i * 3] * 1.3) * 0.4;
    haze[i * 3 + 2] = (Math.random() - 0.5) * 2.4;
  }
  const city = sample((c, s) => {
    const base = s * 0.78;
    const r = seeded(3);
    for (let x = s * 0.04; x < s * 0.96; ) {
      const bw = s * (0.03 + r() * 0.05);
      const bh = s * (0.08 + r() * 0.22);
      if (Math.abs(x - s * 0.5) > s * 0.12) c.fillRect(x, base - bh, bw, bh);
      x += bw + 2;
    }
    c.fillRect(s * 0.4, base - s * 0.2, s * 0.2, s * 0.2);
    for (const m of [0.39, 0.585]) {
      c.fillRect(s * m, base - s * 0.42, s * 0.025, s * 0.42);
      c.beginPath();
      c.arc(s * (m + 0.0125), base - s * 0.42, s * 0.02, 0, 7);
      c.fill();
    }
    c.globalCompositeOperation = 'destination-out';
    c.beginPath();
    c.ellipse(s * 0.5, base - s * 0.06, s * 0.045, s * 0.08, 0, Math.PI, 0);
    c.rect(s * 0.455, base - s * 0.06, s * 0.09, s * 0.06);
    c.fill();
    c.globalCompositeOperation = 'source-over';
    c.fillRect(s * 0.02, base, s * 0.96, s * 0.015);
  });
  const lungs = sample((c, s) => {
    c.fillRect(s * 0.485, s * 0.12, s * 0.03, s * 0.26);
    c.lineWidth = s * 0.025;
    c.lineCap = 'round';
    c.beginPath();
    c.moveTo(s * 0.5, s * 0.37);
    c.lineTo(s * 0.4, s * 0.46);
    c.moveTo(s * 0.5, s * 0.37);
    c.lineTo(s * 0.6, s * 0.46);
    c.stroke();
    for (const side of [-1, 1]) {
      c.beginPath();
      c.ellipse(s * (0.5 + side * 0.17), s * 0.58, s * 0.13, s * 0.27, side * 0.12, 0, 7);
      c.fill();
    }
  });
  const leaf = sample((c, s) => {
    c.save();
    c.translate(s * 0.5, s * 0.52);
    c.rotate(-0.6);
    c.beginPath();
    c.moveTo(0, -s * 0.36);
    c.bezierCurveTo(s * 0.26, -s * 0.2, s * 0.24, s * 0.2, 0, s * 0.34);
    c.bezierCurveTo(-s * 0.24, s * 0.2, -s * 0.26, -s * 0.2, 0, -s * 0.36);
    c.fill();
    c.globalCompositeOperation = 'destination-out';
    c.lineWidth = s * 0.012;
    c.strokeStyle = '#000';
    c.beginPath();
    c.moveTo(0, -s * 0.3);
    c.lineTo(0, s * 0.3);
    for (let i = -2; i <= 2; i++) {
      c.moveTo(0, i * s * 0.1);
      c.lineTo(s * 0.15, i * s * 0.1 - s * 0.08);
      c.moveTo(0, i * s * 0.1);
      c.lineTo(-s * 0.15, i * s * 0.1 - s * 0.08);
    }
    c.stroke();
    c.restore();
    c.fillRect(s * 0.49, s * 0.8, s * 0.02, s * 0.1);
  });
  return [haze, city, lungs, leaf];
}

const COLORS = ['#B9A78F', '#E9E7E2', '#F29C33', '#9FC79A'].map((c) => new THREE.Color(c));

export function Morph({ webgl, reduced }: { webgl: boolean; reduced: boolean }) {
  const { t } = useTranslation();
  const section = useRef<HTMLElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const lines = useRef<(HTMLSpanElement | null)[]>([]);
  const progress = useRef(0);
  const { scrollYProgress } = useScroll({ target: section, offset: ['start start', 'end end'] });

  const placeLines = (a: number) =>
    lines.current.forEach((el, i) => {
      if (!el) return;
      const d = Math.abs(a - i);
      el.style.opacity = String(Math.max(0, 1 - d * 1.6));
      el.style.transform = `translateY(${(i - a) * 30}px)`;
    });

  useMotionValueEvent(scrollYProgress, 'change', (v) => {
    progress.current = v;
    if (!webgl) placeLines(Math.round(v * 3));
  });

  useEffect(() => {
    placeLines(0);
    const cv = canvas.current;
    if (!webgl || !cv) return;
    const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    camera.position.z = 11;
    const targets = shapes();
    const pos = new Float32Array(targets[0]);
    const seeds = new Float32Array(COUNT).map(() => Math.random());
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('seed', new THREE.BufferAttribute(seeds, 1));
    const mat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: { uC: { value: COLORS[0].clone() }, uT: { value: 0 }, uPx: { value: Math.min(window.devicePixelRatio || 1, 2) } },
      vertexShader: `attribute float seed; uniform float uT; uniform float uPx; varying float vA;
        void main(){ vec3 p=position; p.x+=sin(uT*.6+seed*20.)*.03; p.y+=cos(uT*.5+seed*17.)*.03;
          vec4 mv=modelViewMatrix*vec4(p,1.); gl_Position=projectionMatrix*mv; gl_PointSize=(1.2+seed*2.2)*uPx*(9./-mv.z); vA=.45+seed*.55; }`,
      fragmentShader: 'uniform vec3 uC; varying float vA; void main(){ vec2 d=gl_PointCoord-.5; if(dot(d,d)>.25) discard; gl_FragColor=vec4(uC,vA); }',
    });
    const points = new THREE.Points(geo, mat);
    scene.add(points);
    const resize = () => {
      const r = cv.getBoundingClientRect();
      renderer.setSize(r.width, r.height, false);
      camera.aspect = r.width / Math.max(1, r.height);
      camera.position.z = camera.aspect < 0.9 ? 15 : 11;
      camera.updateProjectionMatrix();
    };
    const ro = new ResizeObserver(resize);
    ro.observe(cv);
    resize();
    let visible = false;
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(cv);
    let a = 0;
    let raf = 0;
    const color = new THREE.Color();
    const loop = (ms: number) => {
      raf = requestAnimationFrame(loop);
      if (!visible) return;
      const goal = reduced ? Math.round(progress.current * 3) : progress.current * 3;
      a += (goal - a) * 0.08;
      const k = Math.min(2, Math.floor(a));
      const f = a - k;
      const e = f * f * (3 - 2 * f);
      const from = targets[k];
      const to = targets[k + 1];
      for (let i = 0; i < COUNT; i++) {
        const m = Math.min(1, Math.max(0, e * 1.4 - seeds[i] * 0.4));
        for (let j = 0; j < 3; j++) pos[i * 3 + j] = from[i * 3 + j] + (to[i * 3 + j] - from[i * 3 + j]) * m;
      }
      geo.attributes.position.needsUpdate = true;
      mat.uniforms.uC.value.copy(color.copy(COLORS[k]).lerp(COLORS[k + 1], e));
      mat.uniforms.uT.value = ms / 1000;
      points.rotation.y = reduced ? 0 : Math.sin(ms / 4000) * 0.25;
      placeLines(a);
      renderer.render(scene, camera);
    };
    raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      geo.dispose();
      mat.dispose();
      renderer.dispose();
    };
  }, [webgl, reduced]);

  const copy = [t('landing.morph.l1'), t('landing.morph.l2'), t('landing.morph.l3'), t('landing.morph.l4')];
  return (
    <section ref={section} id="morph" className="vnl-morph" aria-label={copy.join(' ')}>
      <div className="vnl-morph-pin">
        {webgl && <canvas ref={canvas} className="vnl-morph-canvas" aria-hidden />}
        <p className="vnl-morph-side">{t('landing.morph.side')}</p>
        <div className="vnl-morph-text" aria-hidden>
          {copy.map((line, i) => (
            <span key={i} ref={(el) => void (lines.current[i] = el)} className="vnl-morph-line">
              {line}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}
