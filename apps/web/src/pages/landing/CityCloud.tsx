// Landing 3D (master §12.7, §12.8): R3F point cloud of Hyderabad, coloured by live ward NAQI, drifting with
// wind. Lazy chunk, DPR <= 1.5, <= 8k points desktop / <= 2k mobile, paused off-screen. No WebGL / reduced
// motion falls back to a still image (rendered by the caller; this component assumes WebGL is available).
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import type { Naqi, Ward } from '@/contract/types';
import { BAND_COLORS } from '@/lib/naqi/band';

const CENTER = { lat: 17.405, lng: 78.46 };
const SCALE = 42;
const toScene = (lat: number, lng: number): [number, number] => [(lng - CENTER.lng) * SCALE, -(lat - CENTER.lat) * SCALE];

function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const gauss = (r: () => number) => Math.sqrt(-2 * Math.log(r() + 1e-9)) * Math.cos(2 * Math.PI * r());

const vertex = /* glsl */ `
  attribute vec3 color;
  attribute float size;
  attribute float phase;
  uniform float uTime;
  uniform float uPixelRatio;
  uniform vec2 uWind;
  varying vec3 vColor;
  varying float vAlpha;
  void main() {
    vec3 p = position;
    p.x += uWind.x * sin(uTime * 0.05 + phase * 6.2831) * 0.6;
    p.z += uWind.y * sin(uTime * 0.05 + phase * 6.2831) * 0.6;
    p.y += sin(uTime * 0.6 + phase * 6.2831) * 0.03 * size;
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mv;
    float twinkle = 0.75 + 0.25 * sin(uTime * 1.7 + phase * 40.0);
    gl_PointSize = size * uPixelRatio * (70.0 / -mv.z) * twinkle;
    vColor = color;
    vAlpha = clamp(size / 3.0, 0.3, 1.0);
  }
`;
const fragment = /* glsl */ `
  varying vec3 vColor;
  varying float vAlpha;
  void main() {
    vec2 c = gl_PointCoord - 0.5;
    float d = length(c);
    if (d > 0.5) discard;
    float core = smoothstep(0.5, 0.0, d);
    gl_FragColor = vec4(vColor, core * core * vAlpha);
  }
`;

function buildCloud(wards: Ward[], naqiByWard: Map<string, Naqi>, budget: number) {
  const r = rng(20260101);
  const perWard = wards.length ? Math.floor(budget / wards.length) : 0;
  const total = perWard * wards.length;
  const pos = new Float32Array(total * 3);
  const col = new Float32Array(total * 3);
  const size = new Float32Array(total);
  const phase = new Float32Array(total);
  const tmp = new THREE.Color();
  let i = 0;
  for (const w of wards) {
    const naqi = naqiByWard.get(w.id);
    const fill = naqi ? BAND_COLORS[naqi.band].fill : '#8FA3C8';
    tmp.set(fill);
    for (let k = 0; k < perWard; k++, i++) {
      const [x, z] = toScene(w.centroid[1] + gauss(r) * 0.011, w.centroid[0] + gauss(r) * 0.012);
      pos.set([x, 0, z], i * 3);
      col.set([tmp.r, tmp.g, tmp.b], i * 3);
      size[i] = 1.0 + r() * 1.3;
      phase[i] = r();
    }
  }
  return { pos, col, size, phase };
}

function Cloud({ wards, naqiByWard, budget, windDeg }: { wards: Ward[]; naqiByWard: Map<string, Naqi>; budget: number; windDeg: number }) {
  const { gl } = useThree();
  const mat = useRef<THREE.ShaderMaterial>(null);
  const cloud = useMemo(() => buildCloud(wards, naqiByWard, budget), [wards, naqiByWard, budget]);
  const wind = useMemo(() => {
    const rad = (windDeg * Math.PI) / 180;
    return [Math.sin(rad), Math.cos(rad)] as const;
  }, [windDeg]);
  const uniforms = useMemo(
    () => ({ uTime: { value: 0 }, uPixelRatio: { value: Math.min(gl.getPixelRatio(), 1.5) }, uWind: { value: new THREE.Vector2(...wind) } }),
    [gl, wind],
  );
  useFrame(({ clock }) => {
    if (mat.current) mat.current.uniforms.uTime.value = clock.elapsedTime;
  });
  return (
    <points>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[cloud.pos, 3]} />
        <bufferAttribute attach="attributes-color" args={[cloud.col, 3]} />
        <bufferAttribute attach="attributes-size" args={[cloud.size, 1]} />
        <bufferAttribute attach="attributes-phase" args={[cloud.phase, 1]} />
      </bufferGeometry>
      <shaderMaterial ref={mat} vertexShader={vertex} fragmentShader={fragment} uniforms={uniforms} transparent depthWrite={false} blending={THREE.AdditiveBlending} />
    </points>
  );
}

function Rig({ children }: { children: ReactNode }) {
  const group = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    if (group.current) group.current.rotation.y = 0.35 + Math.sin(clock.elapsedTime * 0.04) * 0.08;
  });
  return (
    <group rotation={[0.55, 0, 0]}>
      <group ref={group}>{children}</group>
    </group>
  );
}

export interface CityCloudProps {
  wards: Ward[];
  naqiByWard: Map<string, Naqi>;
  windDeg: number;
  mobile: boolean;
}

export default function CityCloud({ wards, naqiByWard, windDeg, mobile }: CityCloudProps) {
  const wrap = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(true);
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { threshold: 0.01 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  const budget = mobile ? 2000 : 8000;
  return (
    <div ref={wrap} className="absolute inset-0" aria-hidden>
      <Canvas dpr={[1, 1.5]} frameloop={visible ? 'always' : 'never'} camera={{ position: [0, 9, 15], fov: mobile ? 62 : 44 }} gl={{ antialias: false, alpha: true, powerPreference: 'high-performance' }}>
        <Rig>
          <Cloud wards={wards} naqiByWard={naqiByWard} budget={budget} windDeg={windDeg} />
        </Rig>
      </Canvas>
    </div>
  );
}
