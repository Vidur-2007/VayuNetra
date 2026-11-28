// A Diwali incident summary for the landing's five live elements (master §12.8: What·Where·Why·Next·Do).
// Honest wording per master §2.4: "leading hypothesis", never "caused by" or a named facility.
export interface LandingIncidentSummary {
  city_naqi: number;
  city_band: string;
  hotspot_count: number;
  leading_hypothesis: string;
  episode_probability: number;
  last_verified_action: string;
  is_replay: true;
  episode_id: 'diwali_2025';
}

export const LANDING_INCIDENT: LandingIncidentSummary = {
  city_naqi: 184,
  city_band: 'Moderate',
  hotspot_count: 3,
  leading_hypothesis: 'Biomass/firecracker burning, evidence-weighted 55-70%',
  episode_probability: 0.72,
  last_verified_action: 'Charminar ward — construction dust control — verified 18% PM2.5 reduction',
  is_replay: true,
  episode_id: 'diwali_2025',
};
