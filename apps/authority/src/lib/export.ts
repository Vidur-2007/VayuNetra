// Exports (C7): incident PDF (jsPDF) and incidents + assignments workbook (SheetJS). Both libraries load only
// when an export is requested (§12.10: PDF in a lazy chunk).
import type { Action, Assignment, Incident, Investigation, Verification } from '@/contract/types';
import { fmtDateTime, humanize } from './format';
import { SOURCE_LABEL } from './sources';

/** jsPDF's built-in font is WinAnsi: keep µ and ³, spell the rupee as INR, drop other scripts. */
const pdfSafe = (s: string) =>
  s
    .replace(/₹/g, 'INR ')
    .replace(/[–—]/g, '-')
    .replace(/[^\u0000-ÿ]/g, '');

export async function exportIncidentPdf(args: {
  incident: Incident;
  wardName: string;
  investigation?: Investigation;
  assignments: Assignment[];
  actions: Action[];
  verification?: Verification;
}) {
  const { jsPDF } = await import('jspdf');
  const { incident: i, wardName, investigation: inv, assignments, actions, verification: v } = args;
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const W = doc.internal.pageSize.getWidth();
  const M = 48;
  let y = M;
  const line = (text: string, size = 11, bold = false, gap = 6) => {
    doc.setFont('helvetica', bold ? 'bold' : 'normal');
    doc.setFontSize(size);
    for (const l of doc.splitTextToSize(pdfSafe(text), W - 2 * M) as string[]) {
      if (y > doc.internal.pageSize.getHeight() - M) {
        doc.addPage();
        y = M;
      }
      doc.text(l, M, y);
      y += size * 1.35;
    }
    y += gap;
  };

  line('VayuNetra · Incident report', 9, false, 2);
  line(`${humanize(i.kind)} in ${wardName}: ${i.pollutant.toUpperCase()} peak ${Math.round(i.peak_value)} µg/m³`, 18, true, 4);
  line(`Status: ${humanize(i.status)} · Severity: ${humanize(i.severity)} · Detected ${fmtDateTime(i.detected_at)} IST${i.is_replay ? ' · Replay data' : ''}`, 10, false, 12);
  if (i.summary) line(i.summary, 11, false, 12);

  const hyps = [...(inv?.hypotheses ?? [])].sort((a, b) => a.rank - b.rank);
  if (hyps.length) {
    line('Probable sources (evidence-weighted contribution, as ranges)', 13, true);
    for (const h of hyps) line(`${h.rank}. ${SOURCE_LABEL[h.source]}: ${h.contribution_low}-${h.contribution_high} %, ${h.strength} strength`, 11, false, 2);
    y += 10;
  }

  if (assignments.length) {
    line('Assigned actions', 13, true);
    for (const a of assignments) {
      const act = actions.find((x) => x.id === a.action_id);
      line(`${act?.name ?? a.action_id} · ${a.department} · due ${fmtDateTime(a.deadline)} IST · ${humanize(a.status)}`, 11, false, 2);
    }
    y += 10;
  }

  if (v) {
    line('Verification', 13, true);
    line(`Effect ${v.effect.toFixed(1)} µg/m³ (95 % CI ${v.ci_low.toFixed(1)} to ${v.ci_high.toFixed(1)}), ${humanize(v.method)}, comparison ward ${v.control_ward ?? 'none'}.`, 11, false, 2);
    for (const w of v.warnings) line(`! ${w}`, 10, false, 2);
    y += 10;
  }

  line(`Generated ${fmtDateTime(new Date().toISOString())} IST by VayuNetra. Effects and costs are assumptions; contributions are evidence-weighted ranges, not measured apportionment. Alerts in Hindi and Telugu are in the app.`, 9);
  doc.save(`vayunetra-${i.id}.pdf`);
}

export async function exportIncidentsXlsx(incidents: Incident[], wardName: (id: string) => string, assignments: Assignment[] = []) {
  const XLSX = await import('xlsx');
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(
    wb,
    XLSX.utils.json_to_sheet(
      incidents.map((i) => ({
        id: i.id,
        ward: wardName(i.ward_id),
        ward_id: i.ward_id,
        kind: i.kind,
        pollutant: i.pollutant,
        peak_ug_m3: i.peak_value,
        severity: i.severity,
        status: i.status,
        detected_at_utc: i.detected_at,
        replay: i.is_replay,
        summary: i.summary ?? '',
      })),
    ),
    'Incidents',
  );
  if (assignments.length) XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(assignments), 'Assignments');
  XLSX.writeFile(wb, `vayunetra-incidents-${new Date().toISOString().slice(0, 10)}.xlsx`);
}
