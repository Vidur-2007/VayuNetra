// Citizen report responses — mock, master §7.3 CitizenReport. Status moves received -> checked -> linked
// on a short delay so the Report screen can show the "linked to incident" bright moment (master §12.8).
import type { CitizenReport } from '@/contract/types';

const reports = new Map<string, CitizenReport>();

export function createMockReport(input: {
  kind: CitizenReport['kind'];
  lat: number;
  lng: number;
  text?: string;
  lang: CitizenReport['lang'];
  photo_url?: string;
}): CitizenReport {
  const id = `cr-${Math.random().toString(36).slice(2, 9)}`;
  const report: CitizenReport = {
    id,
    kind: input.kind,
    lat: input.lat,
    lng: input.lng,
    photo_url: input.photo_url,
    text: input.text,
    lang: input.lang,
    created_at: new Date().toISOString(),
    status: 'received',
  };
  reports.set(id, report);
  // Simulate the investigation pipeline noticing the report (master §6, step: source_attribution's citizen_report tool).
  setTimeout(() => {
    const r = reports.get(id);
    if (r) reports.set(id, { ...r, status: 'checked' });
  }, 2500);
  setTimeout(() => {
    const r = reports.get(id);
    if (r) reports.set(id, { ...r, status: 'linked', incident_id: 'inc-diwali-2025-01' });
  }, 5000);
  return report;
}

export function getMockReports(ids: string[]): CitizenReport[] {
  return ids.map((id) => reports.get(id)).filter((r): r is CitizenReport => !!r);
}
