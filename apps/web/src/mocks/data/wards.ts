// Hyderabad wards — demo city (master §1). Centroids are approximate, enough for the point cloud and map pins.
import type { Ward } from '@/contract/types';

export const WARDS: Ward[] = [
  { id: 'w-secunderabad', name: 'Secunderabad', centroid: [78.4983, 17.4399], population: 210000 },
  { id: 'w-begumpet', name: 'Begumpet', centroid: [78.4669, 17.4432], population: 180000 },
  { id: 'w-abids', name: 'Abids', centroid: [78.4772, 17.3927], population: 150000 },
  { id: 'w-kukatpally', name: 'Kukatpally', centroid: [78.4138, 17.4849], population: 320000 },
  { id: 'w-madhapur', name: 'Madhapur', centroid: [78.3915, 17.4483], population: 260000 },
  { id: 'w-charminar', name: 'Charminar', centroid: [78.4747, 17.3616], population: 290000 },
  { id: 'w-lb-nagar', name: 'L.B. Nagar', centroid: [78.5532, 17.3465], population: 275000 },
  { id: 'w-uppal', name: 'Uppal', centroid: [78.5591, 17.4019], population: 195000 },
];

export const WARD_BY_ID = new Map(WARDS.map((w) => [w.id, w]));
