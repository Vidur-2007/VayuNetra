// Subscribes the shell to A's data stream and B's intel stream; updates queries, notifications and toasts.
import { useNavigate } from 'react-router';
import { useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import type { Alert, Incident, PollutionEvent, ReplayState } from '@/contract/types';
import { qk, streams } from '@/lib/api/endpoints';
import { useEventStream } from '@/lib/live/useEventStream';
import { useNotes, usePulse } from '@/lib/notifications';
import { POLLUTANT_LABEL } from '@/lib/naqi';
import { fmt } from '@/lib/format';

const dataStream = streams.data();
const intelStream = streams.intel();

export function LiveFeeds() {
  const qc = useQueryClient();
  const push = useNotes((s) => s.push);
  const firePulse = usePulse((s) => s.fire);
  const navigate = useNavigate();

  useEventStream(dataStream, {
    replay_tick: (d) => {
      qc.setQueryData(qk.replay, d as ReplayState);
      // A new replay hour: hotspots and air values move with it.
      void qc.invalidateQueries({ queryKey: qk.hotspots });
      void qc.invalidateQueries({ queryKey: ['air'] });
    },
    pollution_event: (d) => {
      const e = d as PollutionEvent;
      push({ id: `evt-${e.id}`, title: `${POLLUTANT_LABEL[e.pollutant]} spike detected`, body: `${fmt(e.value)} µg/m³ · baseline ${fmt(e.baseline)} · z ${e.z}`, at: e.detected_at });
      void qc.invalidateQueries({ queryKey: ['events'] });
      void qc.invalidateQueries({ queryKey: qk.hotspots });
    },
    naqi_updated: () => void qc.invalidateQueries({ queryKey: ['air'] }),
  });

  useEventStream(intelStream, {
    incident_opened: (d) => {
      const inc = d as Incident;
      void qc.invalidateQueries({ queryKey: ['incidents'] });
      firePulse({ id: inc.id, lat: inc.lat, lng: inc.lng });
      push({ id: `inc-${inc.id}`, title: 'Incident opened', body: inc.summary ?? `${POLLUTANT_LABEL[inc.pollutant]} ${fmt(inc.peak_value)} µg/m³`, at: inc.detected_at, href: `/incident/${inc.id}` });
      toast('Incident opened · investigation started', {
        id: `inc-${inc.id}`,
        description: `${POLLUTANT_LABEL[inc.pollutant]} ${fmt(inc.peak_value)} µg/m³ · ${inc.severity}`,
        action: { label: 'Open', onClick: () => navigate(`/incident/${inc.id}`) },
      });
    },
    incident_updated: (d) => {
      const inc = d as Incident;
      void qc.invalidateQueries({ queryKey: ['incidents'] });
      void qc.invalidateQueries({ queryKey: qk.incident(inc.id) });
      if (inc.status === 'awaiting_approval')
        push({ id: `appr-${inc.id}`, title: 'Findings ready for approval', body: inc.summary, at: new Date().toISOString(), href: `/incident/${inc.id}` });
    },
    alert_created: (d) => {
      const a = d as Alert;
      void qc.invalidateQueries({ queryKey: ['alerts'] });
      push({ id: `al-${a.id}`, title: 'Alert issued', body: a.message.en, at: a.created_at });
    },
  });

  return null;
}
