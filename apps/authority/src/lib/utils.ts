import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** GeoJSON / contract centroids are [lng, lat]; Leaflet wants [lat, lng]. */
export const toLatLng = (c: [number, number]): [number, number] => [c[1], c[0]];
