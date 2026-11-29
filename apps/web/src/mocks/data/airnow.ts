// AirNow per ward — mock, master §7.3 AirNow / Naqi / Reading / Weather.
import type { AirNow, Naqi, Provenance, Reading, Weather } from '@/contract/types';
import { bandForValue } from '@/lib/naqi/band';
import { WARDS } from './wards';
import { rng, seedFrom } from './rng';

const now = () => new Date().toISOString();

function provenance(origin: Provenance['origin'], provider: string, extra: Partial<Provenance> = {}): Provenance {
  return {
    origin,
    provider,
    is_simulated: origin === 'simulated',
    generated_at: now(),
    resolution: 'ward',
    averaging_period: '24h',
    quality_score: 0.9,
    ...extra,
  };
}

function naqiFor(wardId: string): Naqi {
  const r = rng(seedFrom(wardId));
  // A handful of wards near traffic corridors/hotspots run worse; keeps the map/legend meaningful in mock mode.
  const base = wardId === 'w-charminar' || wardId === 'w-uppal' ? 210 : wardId === 'w-abids' ? 140 : 70;
  const value = Math.round(base + r() * 60);
  return {
    value,
    band: bandForValue(value),
    dominant: 'pm25',
    sufficient: true,
    sub_indices: { pm25: value, pm10: Math.round(value * 0.8), no2: Math.round(value * 0.4) },
    provenance: provenance('observed', 'openaq', { observed_at: now(), quality_score: 0.88 }),
  };
}

function readingsFor(wardId: string, naqi: Naqi): Reading[] {
  const stationId = `${wardId}-s1`;
  return [
    { station_id: stationId, pollutant: 'pm25', value: naqi.sub_indices.pm25 ?? naqi.value, unit: 'ug/m3', provenance: naqi.provenance },
    { station_id: stationId, pollutant: 'pm10', value: naqi.sub_indices.pm10 ?? naqi.value * 0.8, unit: 'ug/m3', provenance: naqi.provenance },
    { station_id: stationId, pollutant: 'no2', value: naqi.sub_indices.no2 ?? naqi.value * 0.4, unit: 'ug/m3', provenance: naqi.provenance },
  ];
}

function weatherFor(wardId: string): Weather {
  const r = rng(seedFrom(wardId + 'wx'));
  return {
    temp_c: Math.round(22 + r() * 10),
    rh: Math.round(40 + r() * 30),
    wind_speed_ms: Math.round((1 + r() * 4) * 10) / 10,
    wind_dir_deg: Math.round(r() * 360),
    blh_m: Math.round(300 + r() * 500),
    provenance: provenance('observed', 'open-meteo-weather', { observed_at: now(), resolution: 'grid-11km' }),
  };
}

export function airNowForWard(wardId: string): AirNow {
  const ward = WARDS.find((w) => w.id === wardId) ?? WARDS[0];
  const naqi = naqiFor(ward.id);
  const pm25 = naqi.sub_indices.pm25 ?? naqi.value;
  return {
    place: { ward_id: ward.id, name: ward.name, lat: ward.centroid[1], lng: ward.centroid[0] },
    naqi,
    readings: readingsFor(ward.id, naqi),
    weather: weatherFor(ward.id),
    cigarettes_equiv: Math.round((pm25 / 22) * 10) / 10,
  };
}

export function airNowForLatLng(lat: number, lng: number): AirNow {
  const nearest = WARDS.reduce((best, w) => {
    const d = (w.centroid[1] - lat) ** 2 + (w.centroid[0] - lng) ** 2;
    const bd = (best.centroid[1] - lat) ** 2 + (best.centroid[0] - lng) ** 2;
    return d < bd ? w : best;
  }, WARDS[0]);
  return airNowForWard(nearest.id);
}

export function allWardsNaqi(): { ward_id: string; naqi: Naqi }[] {
  return WARDS.map((w) => ({ ward_id: w.id, naqi: naqiFor(w.id) }));
}
